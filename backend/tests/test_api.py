import os
os.environ['DATABASE_URL'] = os.environ.get('TEST_DATABASE_URL','postgresql:///clausetrace_test?host=/private/tmp&port=55439')
from fastapi.testclient import TestClient
from clausetrace.api import app
import pytest

@pytest.fixture(autouse=True)
def finish_prior_test_jobs():
    from clausetrace.db import initialize
    from clausetrace.worker import run_once
    initialize()
    while run_once():
        pass



def test_end_to_end_review_correction_and_isolation():
    from clausetrace.worker import run_once
    with TestClient(app) as client:
        r = client.post('/api/bundles',json={'title':'Test service agreement'})
        assert r.status_code == 201
        bundle = r.json()['id']
        r = client.post(f'/api/bundles/{bundle}/documents',files={'file':('service.html',b'<h1>Services</h1><p>Either party may prevent renewal with 60 days notice.</p>','text/html')})
        assert r.status_code == 202
        run_once()
        detail = client.get(f'/api/bundles/{bundle}').json()
        assert detail['documents'][0]['status'] == 'ready'
        assert detail['documents'][0]['blocks'][1]['text'].endswith('60 days notice.')
        r = client.post(f'/api/bundles/{bundle}/reviews',json={'mode':'extractive'})
        assert r.status_code == 202
        same = client.post(f'/api/bundles/{bundle}/reviews',json={'mode':'extractive'})
        assert same.json()['id'] == r.json()['id']
        run_once()
        detail = client.get(f'/api/bundles/{bundle}').json()
        review = detail['review']
        assert review['mode'] == 'extractive'
        assert all(f['status'] == 'unassessed' for f in review['findings'])
        finding = next(f for f in review['findings'] if f['category'] == 'Non-renewal')
        assert finding['citations'][0]['quote'].endswith('60 days notice.')
        event = {'review_id':review['id'],'action':'corrected','note':'This prevents renewal; it is not early termination.'}
        url = f"/api/bundles/{bundle}/findings/{finding['id']}/events"
        assert client.post(url,json=event).status_code == 201
        refreshed = client.get(f'/api/bundles/{bundle}').json()
        assert refreshed['events'][-1]['note'] == event['note']
        assert refreshed['review']['findings'] == review['findings']
        other = client.post('/api/bundles',json={'title':'Other bundle'}).json()['id']
        assert client.post(f"/api/bundles/{other}/findings/{finding['id']}/events",json=event).status_code == 404
        assert client.post(url,json={**event,'review_id':'stale'}).status_code == 409
        assert client.get(f'/api/bundles/{bundle}/export').json()['review']['id'] == review['id']


def test_empty_bundle_and_failed_document_cannot_be_reviewed():
    from clausetrace.worker import run_once
    with TestClient(app) as client:
        r=client.post('/api/bundles',json={'title':'Empty'})
        assert r.status_code==201
        bid=r.json()['id']
        assert client.post(f'/api/bundles/{bid}/reviews',json={'mode':'extractive'}).status_code==409
        assert client.post(f'/api/bundles/{bid}/documents',files={'file':('bad.exe',b'data')}).status_code==415
        assert client.post(f'/api/bundles/{bid}/documents',files={'file':('bad.pdf',b'%PDF-broken')}).status_code==202
        run_once()
        data=client.get(f'/api/bundles/{bid}').json()
        assert data['documents'][0]['status']=='failed'
        assert client.post(f'/api/bundles/{bid}/reviews',json={'mode':'extractive'}).status_code==409


def test_sample_citations_resolve_and_labels_are_reference_only():
    with TestClient(app) as client:
        r=client.get('/api/bundles')
        assert r.status_code==200
        sample=next(b for b in r.json() if b['id']=='sample-northstar')
        detail=client.get('/api/bundles/'+sample['id']).json()
        assert detail['review']['mode']=='reference'
        blocks={b['id']:b['text'] for d in detail['documents'] for b in d['blocks']}
        for f in detail['review']['findings']:
            for c in f['citations']:
                assert c['quote'] in blocks[c['block_id']]
        assert client.post('/api/bundles/sample-northstar/reviews',json={'mode':'extractive'}).status_code==409


def test_new_document_blocks_decisions_on_stale_report():
    from clausetrace.worker import run_once
    with TestClient(app) as client:
        bid=client.post('/api/bundles',json={'title':'Stale evidence test'}).json()['id']
        client.post(f'/api/bundles/{bid}/documents',files={'file':('one.html',b'<p>Either party may terminate for a material breach after notice.</p>')})
        run_once()
        client.post(f'/api/bundles/{bid}/reviews',json={'mode':'extractive'});run_once()
        review=client.get(f'/api/bundles/{bid}').json()['review']
        client.post(f'/api/bundles/{bid}/documents',files={'file':('two.html',b'<p>This amendment changes all notice periods to forty-five days.</p>')})
        response=client.post(f"/api/bundles/{bid}/findings/{review['findings'][0]['id']}/events",json={'review_id':review['id'],'action':'accepted'})
        assert response.status_code==409
        run_once()


def test_original_download_is_scoped_to_its_bundle():
    with TestClient(app) as client:
        bid=client.post('/api/bundles',json={'title':'Unrelated bundle'}).json()['id']
        assert client.get(f'/api/bundles/{bid}/documents/sample-msa/original').status_code==404
        original=client.get('/api/bundles/sample-northstar/documents/sample-msa/original')
        assert original.status_code==200
        assert 'attachment' in original.headers['content-disposition']
        assert original.headers['content-type']=='application/octet-stream'
        assert b'Customer may terminate' in original.content


def test_evals_lists_committed_runs_without_contract_text():
    with TestClient(app) as client:
        body = client.get('/api/evals').json()
    assert body['runs'] and all('scores' in r and 'metrics' in r for r in body['runs'])
    assert {'question', 'answerability'} <= set(next(iter(body['cases'].values())))
    assert all('quote' not in s for r in body['runs'] for s in r['scores'].values())

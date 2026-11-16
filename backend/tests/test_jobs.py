import os
os.environ['DATABASE_URL']=os.environ.get('TEST_DATABASE_URL','postgresql:///clausetrace_test?host=/private/tmp&port=55439')
from hashlib import sha256
import pytest
from clausetrace.db import connect,initialize,uid
from clausetrace import worker


@pytest.fixture(autouse=True)
def drain():
    initialize()
    while worker.run_once(): pass


def enqueue(tmp_path):
    bid,did,jid=uid(),uid(),uid()
    raw=b'<p>Customer may terminate for convenience with thirty days written notice.</p>'
    path=tmp_path/'agreement.html';path.write_bytes(raw)
    with connect() as c:
        c.execute('INSERT INTO bundles(id,title) VALUES (%s,%s)',(bid,'Lease test'))
        c.execute('INSERT INTO documents(id,bundle_id,filename,sha256,storage_path) VALUES (%s,%s,%s,%s,%s)',(did,bid,'agreement.html',sha256(raw).hexdigest(),str(path)))
        c.execute("INSERT INTO jobs(id,bundle_id,document_id,kind) VALUES (%s,%s,%s,'ingest')",(jid,bid,did))
    return bid,did,jid


@pytest.mark.parametrize('stale_fails',[False,True])
def test_expired_worker_cannot_overwrite_replacement_success(tmp_path,monkeypatch,stale_fails):
    bid,did,jid=enqueue(tmp_path)
    real_parse=worker.parse_isolated
    entered=False
    def parse_with_replacement(path,name):
        nonlocal entered
        if entered: return real_parse(path,name)
        entered=True
        with connect() as c:
            c.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=%s",(jid,))
        assert worker.run_once()
        if stale_fails: raise ValueError('Old worker failed after lease expiry.')
        return [{'text':'Stale result must not be saved.','page':None,'bbox':None,'locator':'Paragraph 1'}]
    monkeypatch.setattr(worker,'parse_isolated',parse_with_replacement)
    assert worker.run_once()
    with connect() as c:
        job=c.execute('SELECT * FROM jobs WHERE id=%s',(jid,)).fetchone()
        doc=c.execute('SELECT * FROM documents WHERE id=%s',(did,)).fetchone()
    assert job['state']=='complete'
    assert job['attempts']==2
    assert doc['status']=='ready'
    assert doc['blocks'][0]['text']=='Customer may terminate for convenience with thirty days written notice.'


def test_exhausted_lease_marks_document_failed(tmp_path):
    _,did,jid=enqueue(tmp_path)
    with connect() as c:
        c.execute("UPDATE jobs SET state='running',attempts=3,lease_until=now()-interval '1 second' WHERE id=%s",(jid,))
    assert worker.claim_job() is None
    with connect() as c:
        assert c.execute('SELECT state FROM jobs WHERE id=%s',(jid,)).fetchone()['state']=='failed'
        assert c.execute('SELECT status FROM documents WHERE id=%s',(did,)).fetchone()['status']=='failed'

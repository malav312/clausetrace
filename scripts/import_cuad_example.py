#!/usr/bin/env python3
"""Import one inspected CUAD hosting agreement as an explicitly marked text derivative."""
import html
import json
from pathlib import Path
import time
import httpx
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'data/external/cuad/service-candidates.json'
if not source.exists(): raise SystemExit('Run scripts/fetch_cuad.py first.')
contract=next(c for c in json.loads(source.read_text()) if c['title'].startswith('CENTRACKINTERNATIONALINC_'))
body='\n\n'.join(p['context'] for p in contract['paragraphs'])
paragraphs=[p.strip() for p in body.split('\n\n') if p.strip()]
markup='<!doctype html><html><body><h1>CUAD extracted text — Centrack hosting agreement</h1><p>Source: The Atticus Project, CUAD v1, CC BY 4.0. This HTML is a derivative of dataset text, not the original filed agreement. Original page locations have not been verified.</p>'+'\n'.join('<p>'+html.escape(p)+'</p>' for p in paragraphs)+'</body></html>'
path=ROOT/'data/external/cuad/centrack-extracted-text.html'
path.write_text(markup)
with httpx.Client(base_url='http://127.0.0.1:8000/api',timeout=30) as client:
    response=client.get('/bundles'); response.raise_for_status()
    existing=next((b for b in response.json() if b['title']=='Centrack · Public hosting agreement'),None)
    if existing:
        print('Already imported: '+existing['id']); raise SystemExit(0)
    response=client.post('/bundles',json={'title':'Centrack · Public hosting agreement'});response.raise_for_status();bid=response.json()['id']
    response=client.post(f'/bundles/{bid}/documents',files={'file':(path.name,path.read_bytes(),'text/html')});response.raise_for_status()
    for _ in range(30):
        detail=client.get(f'/bundles/{bid}').json()
        if detail['documents'][0]['status']=='ready':break
        if detail['documents'][0]['status']=='failed':raise SystemExit(detail['documents'][0]['error'])
        time.sleep(.5)
    response=client.post(f'/bundles/{bid}/reviews',json={'mode':'extractive'});response.raise_for_status()
    print(json.dumps({'bundle_id':bid,'source_contract':contract['title'],'derivative':str(path),'note':'Original PDF coordinates not verified. All extracted findings remain unassessed.'},indent=2))

from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from typing import Literal
import os
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .db import connect,initialize,uid,RUNTIME
from .documents import MAX_BYTES
from .seed import seed
from . import ai_review
from psycopg.types.json import Jsonb


@asynccontextmanager
async def lifespan(app):
    initialize(); seed()
    yield

app=FastAPI(title='ClauseTrace',version='0.1.0',lifespan=lifespan)

class BundleInput(BaseModel):
    title: str = Field(min_length=1,max_length=160)

class ReviewInput(BaseModel):
    mode: Literal['extractive','model'] = 'extractive'

class EventInput(BaseModel):
    review_id: str
    action: Literal['accepted','flagged','corrected']
    note: str = Field(default='',max_length=4000)


def require_bundle(conn,bid,lock=False):
    row=conn.execute('SELECT * FROM bundles WHERE id=%s'+(' FOR UPDATE' if lock else ''),(bid,)).fetchone()
    if not row: raise HTTPException(404,'Bundle not found.')
    return row


@app.get('/api/health')
def health():
    with connect() as conn: conn.execute('SELECT 1')
    return {'status':'ok','analysis_modes':['extractive','model'],'version':'0.2.0'}


@app.get('/api/capabilities')
def capabilities():
    return {'ai':ai_review.capability()}


@app.get('/api/evals')
def evals():
    """Committed eval runs (text-free scores) with case metadata; needs no database or CUAD download."""
    import json
    from .harness import runs
    from .harness.runner import ROOT, RUNS_DIR
    cases = json.loads((ROOT / 'eval/termination/cases.json').read_text())['cases']
    version = json.loads((ROOT / 'eval/termination/freeze.json').read_text())['version']
    return runs.overview(RUNS_DIR, cases, version)


@app.get('/api/bundles')
def bundles():
    with connect() as conn:
        return conn.execute('SELECT b.*, (SELECT count(*) FROM documents d WHERE d.bundle_id=b.id) AS document_count FROM bundles b ORDER BY b.sample DESC,b.created_at DESC').fetchall()


@app.post('/api/bundles',status_code=201)
def create_bundle(data: BundleInput):
    title=data.title.strip()
    if not title: raise HTTPException(422,'A review name is required.')
    with connect() as conn:
        return conn.execute('INSERT INTO bundles(id,title) VALUES (%s,%s) RETURNING *',(uid(),title)).fetchone()


@app.get('/api/bundles/{bid}')
def bundle_detail(bid: str):
    with connect() as conn:
        bundle=require_bundle(conn,bid)
        bundle['documents']=conn.execute('SELECT id,bundle_id,filename,role,status,error,sha256,blocks,created_at FROM documents WHERE bundle_id=%s ORDER BY created_at,id',(bid,)).fetchall()
        bundle['review']=conn.execute('SELECT * FROM reviews WHERE bundle_id=%s ORDER BY created_at DESC LIMIT 1',(bid,)).fetchone()
        bundle['jobs']=conn.execute('SELECT id,kind,mode,state,error,created_at FROM jobs WHERE bundle_id=%s ORDER BY created_at DESC',(bid,)).fetchall()
        bundle['ai_attempts']=conn.execute('SELECT job_id,state,metadata,error,created_at FROM ai_attempts WHERE bundle_id=%s ORDER BY created_at DESC',(bid,)).fetchall()
        bundle['events']=conn.execute('SELECT * FROM review_events WHERE bundle_id=%s ORDER BY created_at',(bid,)).fetchall()
        bundle['review_stale']=bool(bundle['review'] and any(d['created_at']>bundle['review']['created_at'] for d in bundle['documents']))
        return bundle


@app.post('/api/bundles/{bid}/documents',status_code=202)
async def upload(bid: str, file: UploadFile=File(), role: Literal['agreement','amendment']=Form('agreement')):
    filename=Path((file.filename or '').replace('\\','/')).name
    if Path(filename).suffix.lower() not in {'.pdf','.htm','.html'}:
        raise HTTPException(415,'Upload a text-based PDF or HTML file.')
    raw=await file.read(MAX_BYTES+1)
    await file.close()
    if not raw or len(raw)>MAX_BYTES: raise HTTPException(413,'File must contain data and be at most 20 MB.')
    digest=sha256(raw).hexdigest()
    with connect() as conn:
        bundle=require_bundle(conn,bid,True)
        if bundle['sample']: raise HTTPException(409,'Create a new review to upload documents; the reference sample is fixed.')
        if conn.execute("SELECT 1 FROM jobs WHERE bundle_id=%s AND kind='review' AND state IN ('queued','running')",(bid,)).fetchone():
            raise HTTPException(409,'Wait for the running review before changing its documents.')
        existing=conn.execute('SELECT id,status FROM documents WHERE bundle_id=%s AND sha256=%s',(bid,digest)).fetchone()
        if existing: return existing
        if conn.execute('SELECT count(*) AS n FROM documents WHERE bundle_id=%s',(bid,)).fetchone()['n']>=10:
            raise HTTPException(409,'Maximum ten documents per bundle.')
        path=RUNTIME/'originals'/digest
        path.parent.mkdir(parents=True,exist_ok=True)
        try:
            with path.open('xb') as f: f.write(raw)
        except FileExistsError: pass
        did,jid=uid(),uid()
        conn.execute('INSERT INTO documents(id,bundle_id,filename,role,sha256,storage_path) VALUES (%s,%s,%s,%s,%s,%s)',(did,bid,filename,role,digest,str(path)))
        conn.execute("INSERT INTO jobs(id,bundle_id,document_id,kind) VALUES (%s,%s,%s,'ingest')",(jid,bid,did))
        return {'id':did,'job_id':jid,'status':'queued'}


@app.get('/api/bundles/{bid}/documents/{did}/original')
def original(bid: str,did: str):
    with connect() as conn:
        doc=conn.execute('SELECT * FROM documents WHERE id=%s AND bundle_id=%s',(did,bid)).fetchone()
        if not doc: raise HTTPException(404,'Document not found.')
    return FileResponse(doc['storage_path'],filename=doc['filename'],media_type='application/octet-stream',headers={'X-Content-Type-Options':'nosniff'})


@app.post('/api/bundles/{bid}/reviews',status_code=202)
def start_review(bid: str,data: ReviewInput):
    with connect() as conn:
        bundle=require_bundle(conn,bid,True)
        if bundle['sample']: raise HTTPException(409,'The reference sample is fixed. Create a new review for extraction.')
        docs=conn.execute('SELECT * FROM documents WHERE bundle_id=%s ORDER BY created_at,id',(bid,)).fetchall()
        if not docs or any(d['status']!='ready' for d in docs):
            raise HTTPException(409,'Every document must finish ingestion successfully before review.')
        existing=conn.execute("SELECT * FROM jobs WHERE bundle_id=%s AND kind='review' AND state IN ('queued','running')",(bid,)).fetchone()
        if existing:
            if existing['mode']!=data.mode: raise HTTPException(409,'A different review mode is already running.')
            return existing
        metadata={}
        if data.mode=='model':
            capability=ai_review.capability()
            if not capability['enabled']: raise HTTPException(503,capability['reason'])
            try:
                _,metadata=ai_review.prepare_request(docs,ai_review.settings())
            except ai_review.AIError as exc:
                raise HTTPException(422,str(exc)) from None
        return conn.execute("INSERT INTO jobs(id,bundle_id,kind,mode,request_metadata) VALUES (%s,%s,'review',%s,%s) RETURNING *",(uid(),bid,data.mode,Jsonb(metadata))).fetchone()


@app.get('/api/jobs/{jid}')
def job_detail(jid: str):
    with connect() as conn: row=conn.execute('SELECT id,bundle_id,kind,state,error,attempts FROM jobs WHERE id=%s',(jid,)).fetchone()
    if not row: raise HTTPException(404,'Job not found.')
    return row


@app.post('/api/bundles/{bid}/findings/{fid}/events',status_code=201)
def review_event(bid: str,fid: str,data: EventInput):
    if data.action=='corrected' and not data.note.strip(): raise HTTPException(422,'Add a correction before saving.')
    with connect() as conn:
        require_bundle(conn,bid,True)
        review=conn.execute('SELECT * FROM reviews WHERE bundle_id=%s ORDER BY created_at DESC LIMIT 1',(bid,)).fetchone()
        if not review: raise HTTPException(404,'Review not found.')
        if review['id']!=data.review_id: raise HTTPException(409,'The review changed. Refresh before recording a decision.')
        if not any(f['id']==fid for f in review['findings']): raise HTTPException(404,'Finding not found in this review.')
        if conn.execute('SELECT 1 FROM documents WHERE bundle_id=%s AND created_at>%s',(bid,review['created_at'])).fetchone():
            raise HTTPException(409,'Documents changed. Run extraction again before recording decisions.')
        return conn.execute('INSERT INTO review_events(id,bundle_id,review_id,finding_id,action,note) VALUES (%s,%s,%s,%s,%s,%s) RETURNING *',(uid(),bid,review['id'],fid,data.action,data.note.strip())).fetchone()


@app.get('/api/bundles/{bid}/export')
def export(bid: str):
    return bundle_detail(bid)

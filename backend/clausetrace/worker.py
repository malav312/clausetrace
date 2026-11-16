"""Durable at-least-once jobs with lease fencing and transactional completion."""
import logging
import time
from pathlib import Path
from psycopg.types.json import Jsonb
from .db import connect,initialize,uid
from .documents import parse_isolated
from .review import extractive_review
from .ai_jobs import generate
from .ai_review import AIError


def claim_job():
    with connect() as conn:
        expired=conn.execute("UPDATE jobs SET state='failed',error='AI worker lease expired. Delivery and cost may be unknown; no automatic retry.' WHERE mode='model' AND state='running' AND lease_until<now() RETURNING id").fetchall()
        for row in expired:
            conn.execute("UPDATE ai_attempts SET state='unknown',error='Worker lease expired before completion.',completed_at=now() WHERE job_id=%s AND state IN ('started','generated')",(row['id'],))
        # Exhausted crashed jobs must become visible failures, not remain running forever.
        exhausted=conn.execute("UPDATE jobs SET state='failed', error='Worker lease expired after three attempts.' WHERE state='running' AND lease_until<now() AND attempts>=3 RETURNING document_id").fetchall()
        for row in exhausted:
            if row['document_id']:
                conn.execute("UPDATE documents SET status='failed',error='Worker lease expired.' WHERE id=%s",(row['document_id'],))
        return conn.execute("""UPDATE jobs SET state='running',attempts=attempts+1,lease_token=%s,lease_until=now()+interval '90 seconds'
            WHERE id=(SELECT id FROM jobs WHERE attempts<3 AND ((state='queued' AND available_at<=now()) OR (state='running' AND lease_until<now())) ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *""",(uid(),)).fetchone()


def run_once():
    job=claim_job()
    if not job: return False
    started=time.monotonic()
    try:
        with connect() as conn:
            docs=conn.execute('SELECT * FROM documents WHERE bundle_id=%s ORDER BY created_at,id',(job['bundle_id'],)).fetchall()
        if job['kind']=='ingest':
            doc=next(d for d in docs if d['id']==job['document_id'])
            blocks=parse_isolated(Path(doc['storage_path']),doc['filename'])
            for i,b in enumerate(blocks): b['id']=f"{doc['id']}:{i}"; b['document_id']=doc['id']
            findings=None
        else:
            if not docs or any(d['status']!='ready' for d in docs): raise ValueError('Documents are not ready.')
            if job['mode']=='model':
                findings,metadata=generate(job,docs)
            else:
                findings=extractive_review([b for d in docs for b in d['blocks']])
                metadata={'label':'Keyword evidence baseline — not AI analysis','model':None}
        with connect() as conn:
            # Bundle lock serializes ingestion page totals, reviews, and uploads.
            conn.execute('SELECT id FROM bundles WHERE id=%s FOR UPDATE',(job['bundle_id'],))
            current=conn.execute('SELECT * FROM jobs WHERE id=%s FOR UPDATE',(job['id'],)).fetchone()
            if current['lease_token']!=job['lease_token'] or current['state']!='running': return True
            if findings is None:
                other=conn.execute('SELECT blocks FROM documents WHERE bundle_id=%s AND id<>%s',(job['bundle_id'],job['document_id'])).fetchall()
                page_total=max((b['page'] or 0 for b in blocks),default=0)+sum(max((b['page'] or 0 for b in d['blocks']),default=0) for d in other)
                if page_total>500: raise ValueError('Maximum 500 PDF pages per bundle.')
                conn.execute("UPDATE documents SET blocks=%s,status='ready',error=NULL WHERE id=%s",(Jsonb(blocks),job['document_id']))
            else:
                conn.execute('INSERT INTO reviews(id,bundle_id,job_id,mode,findings,elapsed_ms,metadata) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(job_id) DO NOTHING',(uid(),job['bundle_id'],job['id'],job['mode'],Jsonb(findings),int((time.monotonic()-started)*1000),Jsonb(metadata)))
            if job['mode']=='model':
                conn.execute("UPDATE ai_attempts SET state='complete',completed_at=now() WHERE job_id=%s",(job['id'],))
            conn.execute("UPDATE jobs SET state='complete',completed_at=now() WHERE id=%s",(job['id'],))
    except Exception as exc:
        if job['mode']=='model' and not isinstance(exc,AIError):
            exc=AIError('AI review failed unexpectedly; no automatic retry was made.')
        logging.error('Job %s failed: %s',job['id'],str(exc))
        permanent=job['mode']=='model' or isinstance(exc,ValueError) or job['attempts']>=3
        with connect() as conn:
            row=conn.execute("UPDATE jobs SET state=%s,error=%s,available_at=now()+interval '5 seconds' WHERE id=%s AND lease_token=%s AND state='running' RETURNING id",('failed' if permanent else 'queued',str(exc)[:500],job['id'],job['lease_token'])).fetchone()
            if row and job['document_id'] and permanent:
                conn.execute("UPDATE documents SET status='failed',error=%s WHERE id=%s",(str(exc)[:500],job['document_id']))
    return True


if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    initialize()
    while True:
        if not run_once(): time.sleep(1)

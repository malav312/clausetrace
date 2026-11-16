"""Persist a single paid request per job, including failures and uncertain delivery."""
from contextlib import contextmanager
import threading
import time

from psycopg.types.json import Jsonb
from . import ai_review
from .db import connect


@contextmanager
def renew_lease(job):
    stop, lost = threading.Event(), threading.Event()
    def renew():
        while not stop.wait(15):
            try:
                with connect() as c:
                    row = c.execute(
                        "UPDATE jobs SET lease_until=now()+interval '90 seconds' WHERE id=%s AND lease_token=%s AND state='running' RETURNING id",
                        (job["id"], job["lease_token"])).fetchone()
                    if not row:
                        lost.set()
                        return
            except Exception:
                lost.set()
                return
    thread = threading.Thread(target=renew, daemon=True)
    thread.start()
    try:
        yield lost
    finally:
        stop.set()
        thread.join(timeout=5)


def generate(job, docs):
    key = ai_review.local_env().get("OPENAI_API_KEY", "").strip()
    if not key:
        raise ai_review.AIError("OpenAI API key is not configured.")
    queued = job["request_metadata"]
    payload, metadata = ai_review.prepare_request(docs, queued["config"])
    if metadata["request_hash"] != queued["request_hash"]:
        raise ai_review.AIError("Documents or prompt changed after queuing. Start a new review.")
    metadata.update(label="AI draft — exact citations checked, semantic support unverified",
                    **ai_review.usage_metadata(None))
    with connect() as c:
        claimed = c.execute(
            "INSERT INTO ai_attempts(job_id,bundle_id,metadata) VALUES (%s,%s,%s) ON CONFLICT(job_id) DO NOTHING RETURNING job_id",
            (job["id"], job["bundle_id"], Jsonb(metadata))).fetchone()
        if not claimed:
            raise ai_review.AIError("This job already attempted a model request; automatic replay is disabled.")
    start = time.monotonic()
    def audit(values):
        metadata.update(values)
        metadata["elapsed_ms"] = int((time.monotonic()-start)*1000)
        with connect() as c:
            c.execute("UPDATE ai_attempts SET metadata=%s WHERE job_id=%s", (Jsonb(metadata), job["id"]))
    try:
        with renew_lease(job) as lost:
            raw = ai_review.call_provider(payload, key, audit)
            findings = ai_review.parse_findings(raw, docs)
            if lost.is_set():
                raise ai_review.AIError("Worker lost its lease; generated output was not published.")
        audit({"elapsed_ms": int((time.monotonic()-start)*1000)})
        with connect() as c:
            c.execute("UPDATE ai_attempts SET state='generated',metadata=%s WHERE job_id=%s", (Jsonb(metadata), job["id"]))
        return findings, metadata
    except Exception as exc:
        message = str(exc) if isinstance(exc, ai_review.AIError) else "AI review failed unexpectedly; no automatic retry was made."
        metadata["elapsed_ms"] = int((time.monotonic()-start)*1000)
        with connect() as c:
            c.execute("UPDATE ai_attempts SET state='failed',metadata=%s,error=%s,completed_at=now() WHERE job_id=%s",
                      (Jsonb(metadata), message, job["id"]))
        raise ai_review.AIError(message) from None

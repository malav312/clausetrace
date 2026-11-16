import os
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql:///clausetrace_test?host=/private/tmp&port=55439")
import pytest
from fastapi.testclient import TestClient
from clausetrace.api import app
from clausetrace.db import connect, initialize
from clausetrace import worker, ai_review
from test_ai_review import report


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    initialize()
    monkeypatch.setattr(ai_review, "local_env", lambda: {})
    while worker.run_once():
        pass


def ready_bundle(client):
    bid = client.post("/api/bundles", json={"title": "AI integration test"}).json()["id"]
    client.post(f"/api/bundles/{bid}/documents", files={"file": ("agreement.html", b"<p>Customer may terminate on thirty days written notice.</p>")})
    worker.run_once()
    return bid


def fake_provider(payload, key, audit, **kwargs):
    import json
    source = json.loads(payload["input"][0]["content"])
    block = source["documents"][0]["blocks"][0]
    result = report()
    for finding in result["findings"]:
        finding["citations"] = [{"block_id": block["block_id"], "quote": block["text"]}]
    audit({**ai_review.usage_metadata({"input_tokens": 120, "output_tokens": 30}), "response_id": "fixture-response"})
    return result


def test_missing_key_creates_no_model_job(monkeypatch):
    with TestClient(app) as client:
        bid = ready_bundle(client)
        assert client.get("/api/capabilities").json()["ai"]["enabled"] is False
        response = client.post(f"/api/bundles/{bid}/reviews", json={"mode": "model"})
        assert response.status_code == 503
        assert not any(j["kind"] == "review" for j in client.get(f"/api/bundles/{bid}").json()["jobs"])


def test_model_run_persists_usage_and_exact_evidence(monkeypatch):
    monkeypatch.setattr(ai_review, "local_env", lambda: {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(ai_review, "call_provider", fake_provider)
    with TestClient(app) as client:
        bid = ready_bundle(client)
        route = f"/api/bundles/{bid}/reviews"
        job = client.post(route, json={"mode": "model"})
        assert job.status_code == 202
        assert client.post(route, json={"mode": "model"}).json()["id"] == job.json()["id"]
        assert client.post(route, json={"mode": "extractive"}).status_code == 409
        worker.run_once()
        detail = client.get(f"/api/bundles/{bid}").json()
        assert detail["review"]["mode"] == "model"
        assert detail["review"]["metadata"]["input_tokens"] == 120
        assert detail["review"]["metadata"]["prompt_version"] == ai_review.PROMPT_VERSION
        assert len(detail["review"]["findings"]) == 8
        assert detail["ai_attempts"][0]["state"] == "complete"
        assert all(f["status"] == "unassessed" for f in detail["review"]["findings"])


def test_paid_invalid_output_retains_cost_and_previous_review(monkeypatch):
    monkeypatch.setattr(ai_review, "local_env", lambda: {"OPENAI_API_KEY": "test"})
    def invalid(payload, key, audit):
        result = fake_provider(payload, key, audit)
        result["findings"][0]["citations"][0]["quote"] = "Invented legal rule."
        return result
    monkeypatch.setattr(ai_review, "call_provider", invalid)
    with TestClient(app) as client:
        bid = ready_bundle(client)
        route = f"/api/bundles/{bid}/reviews"
        client.post(route, json={"mode": "extractive"})
        worker.run_once()
        before = client.get(f"/api/bundles/{bid}").json()["review"]["id"]
        jid = client.post(route, json={"mode": "model"}).json()["id"]
        worker.run_once()
        detail = client.get(f"/api/bundles/{bid}").json()
        assert detail["review"]["id"] == before
        assert detail["ai_attempts"][0]["state"] == "failed"
        assert detail["ai_attempts"][0]["metadata"]["input_tokens"] == 120
        assert client.get("/api/jobs/" + jid).json()["state"] == "failed"


def test_expired_model_job_is_not_replayed(monkeypatch):
    monkeypatch.setattr(ai_review, "local_env", lambda: {"OPENAI_API_KEY": "test"})
    with TestClient(app) as client:
        bid = ready_bundle(client)
        jid = client.post(f"/api/bundles/{bid}/reviews", json={"mode": "model"}).json()["id"]
        with connect() as c:
            c.execute("UPDATE jobs SET state='running',attempts=1,lease_until=now()-interval '1 second' WHERE id=%s", (jid,))
        assert worker.claim_job() is None
        assert client.get("/api/jobs/" + jid).json()["state"] == "failed"


def test_changed_prompt_after_queue_never_calls_provider(monkeypatch):
    monkeypatch.setattr(ai_review, "local_env", lambda: {"OPENAI_API_KEY": "test"})
    calls = []
    monkeypatch.setattr(ai_review, "call_provider", lambda *args: calls.append(args))
    with TestClient(app) as client:
        bid = ready_bundle(client)
        jid = client.post(f"/api/bundles/{bid}/reviews", json={"mode": "model"}).json()["id"]
        monkeypatch.setattr(ai_review, "INSTRUCTIONS", ai_review.INSTRUCTIONS + " Changed prompt.")
        worker.run_once()
        assert not calls
        detail = client.get(f"/api/bundles/{bid}").json()
        assert detail["review"] is None
        assert detail["ai_attempts"] == []
        assert client.get("/api/jobs/" + jid).json()["state"] == "failed"


def test_lost_lease_preserves_paid_usage_without_publishing(monkeypatch):
    from contextlib import contextmanager
    import threading
    from clausetrace import ai_jobs
    monkeypatch.setattr(ai_review, "local_env", lambda: {"OPENAI_API_KEY": "test"})
    monkeypatch.setattr(ai_review, "call_provider", fake_provider)
    @contextmanager
    def lost_lease(job):
        lost = threading.Event()
        lost.set()
        yield lost
    monkeypatch.setattr(ai_jobs, "renew_lease", lost_lease)
    with TestClient(app) as client:
        bid = ready_bundle(client)
        jid = client.post(f"/api/bundles/{bid}/reviews", json={"mode": "model"}).json()["id"]
        worker.run_once()
        detail = client.get(f"/api/bundles/{bid}").json()
        assert detail["review"] is None
        assert detail["ai_attempts"][0]["metadata"]["input_tokens"] == 120
        assert detail["ai_attempts"][0]["state"] == "failed"
        assert client.get("/api/jobs/" + jid).json()["state"] == "failed"
        assert worker.claim_job() is None

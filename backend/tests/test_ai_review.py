import copy
import json

import httpx
import pytest
from clausetrace.ai_review import (
    AIError, ModelReport, CATEGORIES, prepare_request, parse_findings, call_provider,
    settings, usage_metadata,
)

DOCS = [{"id": "d", "filename": "agreement.html", "role": "agreement", "sha256": "abc",
         "blocks": [{"id": "d:0", "document_id": "d", "text": "Customer may terminate on thirty days written notice."}]}]


def report():
    return {"findings": [
        {"category": category, "title": "Review this clause", "summary": "Customer may terminate on thirty days written notice.",
         "answerability": "answerable", "explanation": "The clause addresses Customer only.",
         "details": {"entitled_party": "Customer", "trigger": None, "notice": "thirty days written notice",
                     "cure_period": None, "fees": None, "surviving_obligations": None},
         "citations": [{"block_id": "d:0", "quote": DOCS[0]["blocks"][0]["text"]}]}
        for category in CATEGORIES]}


def test_validated_quotes_do_not_become_semantically_supported():
    findings = parse_findings(report(), DOCS)
    assert len(findings) == 8
    assert all(f["status"] == "unassessed" for f in findings)
    assert findings[0]["details"]["entitled_party"] == "Customer"


@pytest.mark.parametrize("mutation", ["invented_quote", "foreign_id", "no_evidence", "missing_category", "duplicate_category", "extra_field"])
def test_reject_unsafe_or_incomplete_output(mutation):
    r = report()
    if mutation == "invented_quote": r["findings"][0]["citations"][0]["quote"] = "No fees are due."
    if mutation == "foreign_id": r["findings"][0]["citations"][0]["block_id"] = "other:0"
    if mutation == "no_evidence": r["findings"][0]["citations"] = []
    if mutation == "missing_category": r["findings"].pop()
    if mutation == "duplicate_category": r["findings"][0]["category"] = r["findings"][1]["category"]
    if mutation == "extra_field": r["findings"][0]["supported"] = True
    with pytest.raises(AIError):
        parse_findings(r, DOCS)


def test_missing_information_remains_explicit():
    r = report()
    r["findings"][0].update(answerability="not_found", citations=[], summary="Not stated in supplied text.")
    assert parse_findings(r, DOCS)[0]["status"] == "insufficient"


def test_request_has_complete_bundle_no_tools_and_no_storage():
    payload, meta = prepare_request(DOCS, settings({}))
    assert payload["store"] is False and not payload.get("tools")
    assert payload["text"]["format"]["strict"] is True
    assert DOCS[0]["blocks"][0]["text"] in payload["input"][0]["content"]
    assert "untrusted" in payload["instructions"].lower()
    assert meta["document_hashes"] == {"d": "abc"}
    assert meta["estimated_max_cost_usd"] <= .25


def test_oversize_bundle_is_rejected_not_truncated():
    docs = copy.deepcopy(DOCS)
    docs[0]["blocks"][0]["text"] = "X" * 250_000
    with pytest.raises(AIError, match="size"):
        prepare_request(docs, settings({}))


def test_budget_checked_before_request():
    config = settings({"CLAUSETRACE_MAX_REVIEW_USD": "0.001"})
    with pytest.raises(AIError, match="budget"):
        prepare_request(DOCS, config)


def test_cached_usage_cost_and_unknown_usage():
    result = usage_metadata({"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 200}, "output_tokens": 100})
    assert result["estimated_cost_usd"] == pytest.approx(.001065)
    assert usage_metadata(None)["estimated_cost_usd"] is None


@pytest.mark.parametrize("kind", ["refusal", "incomplete", "error", "timeout", "malformed"])
def test_provider_failure_never_returns_fake_findings(kind):
    called = []
    def handler(request):
        called.append(request)
        if kind == "timeout": raise httpx.ReadTimeout("sensitive upstream text", request=request)
        if kind == "error": return httpx.Response(401, text="secret diagnostic")
        if kind == "malformed": return httpx.Response(200, text="not json")
        return httpx.Response(200, json={"id": "resp", "status": "incomplete" if kind == "incomplete" else "completed",
            "usage": {"input_tokens": 100, "output_tokens": 5},
            "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "private reason"}]}]})
    payload, _ = prepare_request(DOCS, settings({}))
    audit = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AIError) as exc:
            call_provider(payload, "test-key", audit.append, client=client)
    assert len(called) == 1
    assert "secret" not in str(exc.value) and "sensitive" not in str(exc.value)
    assert audit


def test_provider_valid_response_records_usage():
    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == "gpt-5.4-mini-2026-03-17"
        return httpx.Response(200, json={"id": "response-1", "status": "completed", "model": body["model"],
            "usage": {"input_tokens": 100, "output_tokens": 10},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(report())}]}]})
    payload, _ = prepare_request(DOCS, settings({}))
    audit = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = call_provider(payload, "test-key", audit.append, client=client)
    assert result == report()
    assert audit[-1]["response_id"] == "response-1"
    assert audit[-1]["input_tokens"] == 100

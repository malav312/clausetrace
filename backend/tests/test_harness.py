"""Harness tests: no database, no downloaded contracts, no network."""
import json
from types import SimpleNamespace

import pytest

from clausetrace.harness import providers, qa, runner, scorers
from clausetrace.harness.providers import Completion

TEXT = "Either party may terminate on 30 days written notice. Fees remain payable after termination."
NOTICE = (0, 53)


def corpus():
    manifest = {"version": "test",
                "documents": [{"id": "d1", "title": "Contract", "role": "agreement"}],
                "families": [{"id": "f1", "split": "development", "document_ids": ["d1"]},
                             {"id": "f2", "split": "evaluation", "document_ids": ["d1"]}]}
    cases = [
        {"id": "q1", "family_id": "f1", "document_ids": ["d1"], "category": "convenience",
         "question": "Who may terminate without cause?", "answerability": "answerable",
         "evidence": [{"document_id": "d1", "start": NOTICE[0], "end": NOTICE[1]}]},
        {"id": "q2", "family_id": "f1", "document_ids": ["d1"], "category": "missing_information",
         "question": "What is the cure period?", "answerability": "not_found", "evidence": []},
        {"id": "r1", "family_id": "f2", "document_ids": ["d1"], "category": "convenience",
         "question": "Reserved question", "answerability": "answerable", "evidence": []},
    ]
    return manifest, cases, {"d1": TEXT}


def answer(answerability="answerable", quotes=(TEXT[:53],), doc="d1"):
    return {"answerability": answerability, "answer": "Either party, on 30 days written notice.",
            "explanation": "Clause states it.", "citations": [{"document_id": doc, "quote": q} for q in quotes]}


class FakeProvider:
    name, model, settings = "fake", "claude-haiku-5-5", {"effort": "low"}

    def __init__(self, outputs):
        self.outputs, self.calls = outputs, 0

    def complete(self, request, key=None):
        self.calls += 1
        case_q = json.loads(request["input"])["question"]
        out = self.outputs.get(case_q)
        return Completion(out, None if out else "Model refused.", self.model, 5,
                          {"input_tokens": 100, "output_tokens": 50}, 0.001)


# --- prompt and parsing -------------------------------------------------------

def test_request_supplies_only_case_documents_and_no_labels():
    manifest, cases, texts = corpus()
    req = qa.build_request(cases[0], {d["id"]: d for d in manifest["documents"]}, texts)
    body = json.loads(req["input"])
    assert [d["document_id"] for d in body["documents"]] == ["d1"]
    assert "answerability" not in body and "evidence" not in req["input"]
    assert "$ref" not in json.dumps(req["schema"])


def test_parse_locates_exact_quotes_and_flags_invented_ones():
    _, cases, texts = corpus()
    parsed = qa.parse_answer(answer(quotes=(TEXT[:53], "No fees are due.")), cases[0], texts)
    assert parsed["citations"][0] == {"document_id": "d1", "quote": TEXT[:53], "valid": True,
                                      "start": 0, "end": 53, "occurrences": 1, "match": "exact"}
    assert parsed["citations"][1]["valid"] is False


def test_whitespace_only_differences_match_with_original_offsets():
    text = "Either party may terminate on   30 days\n        written notice."
    assert qa.locate("may terminate on 30 days written notice.", text) == (13, len(text), 1, "whitespace")
    # Any non-whitespace difference still fails: hyphens, words and punctuation are kept.
    assert qa.locate("may terminate on 30-days written notice.", text)[3] is None
    assert qa.locate("may terminate on 30 days written notice", text + "x")[3] == "whitespace"
    assert qa.locate("   ", text) == (None, None, 0, None)


def test_strict_exact_rate_reported_beside_tolerant_integrity():
    cites = [{"valid": True, "match": "exact"}, {"valid": True, "match": "whitespace"}, {"valid": False, "match": None}]
    s = scorers.citation_scores(cites)
    assert s["citation_integrity"] == pytest.approx(2 / 3) and s["citation_exact_rate"] == pytest.approx(1 / 3)


def test_citation_to_unsupplied_document_is_invalid_not_a_crash():
    _, cases, texts = corpus()
    parsed = qa.parse_answer(answer(doc="other"), cases[0], texts)
    assert parsed["citations"][0]["valid"] is False


@pytest.mark.parametrize("mutation", ["extra_field", "bad_answerability", "missing_answer"])
def test_schema_violations_raise(mutation):
    _, cases, texts = corpus()
    raw = answer()
    if mutation == "extra_field": raw["confidence"] = 0.9
    if mutation == "bad_answerability": raw["answerability"] = "maybe"
    if mutation == "missing_answer": del raw["answer"]
    with pytest.raises(qa.ParseError):
        qa.parse_answer(raw, cases[0], texts)


# --- scorers --------------------------------------------------------------------

def test_evidence_overlap_math():
    gold = [{"document_id": "d1", "start": 0, "end": 100}]
    half = [{"document_id": "d1", "valid": True, "start": 50, "end": 150}]
    s = scorers.evidence_scores(gold, half)
    assert s == {"evidence_recall": 0.5, "evidence_precision": 0.5, "evidence_hit": True}
    miss = scorers.evidence_scores(gold, [{"document_id": "d1", "valid": False, "start": None, "end": None}])
    assert miss["evidence_recall"] == 0 and miss["evidence_precision"] is None and miss["evidence_hit"] is False


def test_overlapping_citations_are_not_double_counted():
    gold = [{"document_id": "d1", "start": 0, "end": 10}]
    dup = [{"document_id": "d1", "valid": True, "start": 0, "end": 10}] * 2
    assert scorers.evidence_scores(gold, dup)["evidence_precision"] == 1.0


@pytest.mark.parametrize("gold,pred,expected", [
    ("answerable", "answerable", "attempted"), ("answerable", "not_found", "false_abstain"),
    ("not_found", "answerable", "overclaim"), ("needs_external_facts", "not_found", "correct_abstain"),
    ("ambiguous", "needs_external_facts", "false_abstain"),
])
def test_abstention_outcomes(gold, pred, expected):
    assert scorers.outcome(gold, pred) == expected


def test_bootstrap_ci_brackets_mean_and_ignores_none():
    ci = scorers.bootstrap_ci([1, 0, 1, 1, None])
    assert ci["n"] == 4 and ci["low"] <= ci["mean"] <= ci["high"]


# --- runner ---------------------------------------------------------------------

def test_run_writes_versioned_text_free_scores(tmp_path):
    manifest, cases, texts = corpus()
    provider = FakeProvider({cases[0]["question"]: answer(),
                             cases[1]["question"]: answer("answerable", quotes=(TEXT[54:],))})
    out, summary = runner.run_eval(manifest, cases, texts, provider, runs_dir=tmp_path / "runs",
                                   cache_dir=tmp_path / "cache", log=lambda *_: None)
    assert provider.calls == 2  # reserved case excluded
    assert summary["outcomes"] == {"attempted": 1, "overclaim": 1}
    assert summary["metrics"]["evidence_recall"]["mean"] == 1.0
    assert summary["metrics"]["overclaim_rate"]["mean"] == 1.0
    scores_text = (out / "scores.jsonl").read_text()
    assert "terminate" not in scores_text and "Fees" not in scores_text
    assert len(list((tmp_path / "cache").iterdir())) == 2


def test_failures_are_scored_not_dropped(tmp_path):
    manifest, cases, texts = corpus()
    _, summary = runner.run_eval(manifest, cases, texts, FakeProvider({}), runs_dir=tmp_path,
                                 record_cache=False, log=lambda *_: None)
    assert summary["invalid_outputs"] == 2 and summary["metrics"]["answerability_accuracy"]["mean"] == 0


def test_budget_cap_stops_before_overspending(tmp_path):
    manifest, cases, texts = corpus()
    provider = FakeProvider({c["question"]: answer() for c in cases})
    _, summary = runner.run_eval(manifest, cases, texts, provider, runs_dir=tmp_path, max_usd=0.0001,
                                 record_cache=False, log=lambda *_: None)
    assert provider.calls == 0 and summary["stopped"]


def test_reserved_split_is_logged(tmp_path):
    manifest, cases, texts = corpus()
    log = tmp_path / "reserved.jsonl"
    runner.run_eval(manifest, cases, texts, FakeProvider({}), split="reserved", runs_dir=tmp_path / "runs",
                    reserved_log=log, record_cache=False, log=lambda *_: None)
    assert len(log.read_text().splitlines()) == 1


def test_replay_reproduces_recorded_run_for_free(tmp_path):
    manifest, cases, texts = corpus()
    live = FakeProvider({cases[0]["question"]: answer()})
    _, first = runner.run_eval(manifest, cases, texts, live, case_ids=["q1"], runs_dir=tmp_path / "a",
                               cache_dir=tmp_path / "cache", log=lambda *_: None)
    replay = providers.ReplayProvider(tmp_path / "cache", live.name, live.model, live.settings)
    _, second = runner.run_eval(manifest, cases, texts, replay, case_ids=["q1"], runs_dir=tmp_path / "b",
                                log=lambda *_: None)
    assert second["metrics"] == first["metrics"] and second["cost_usd"] == first["cost_usd"]


def test_unknown_split_case_rejected():
    manifest, cases, _ = corpus()
    with pytest.raises(ValueError):
        runner.select_cases(manifest, cases, "dev", case_ids=["r1"])


# --- Anthropic provider (SDK client stubbed) --------------------------------------

def _message(stop_reason="end_turn", text=None):
    return SimpleNamespace(
        model="claude-haiku-5-5", stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text if text is not None else json.dumps(answer()))],
        usage=SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0))


class StubMessages:
    def __init__(self, message):
        self.message, self.kwargs = message, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.message


def test_anthropic_request_shape_and_cost():
    stub = StubMessages(_message())
    p = providers.AnthropicProvider("claude-haiku-5-5", "low", client=SimpleNamespace(messages=stub))
    manifest, cases, texts = corpus()
    c = p.complete(qa.build_request(cases[0], {d["id"]: d for d in manifest["documents"]}, texts))
    assert c.error is None and c.output["answerability"] == "answerable"
    assert c.cost_usd == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1e6)
    fmt = stub.kwargs["output_config"]["format"]
    assert fmt["type"] == "json_schema" and "maxItems" not in json.dumps(fmt["schema"])
    assert "fallbacks" not in stub.kwargs and stub.kwargs["output_config"]["effort"] == "low"


@pytest.mark.parametrize("stop,error", [("refusal", "Model refused."), ("max_tokens", "Output truncated at max_tokens.")])
def test_anthropic_refusal_and_truncation_are_recorded(stop, error):
    p = providers.AnthropicProvider("claude-haiku-5-5", client=SimpleNamespace(messages=StubMessages(_message(stop))))
    c = p.complete({"instructions": "x", "input": "y", "schema": {}})
    assert c.error == error and c.output is None and c.cost_usd is not None

"""Label review: state assembly, decision validation and the local server's write guard."""
import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from importlib import util
from pathlib import Path

import pytest

from clausetrace.harness import qa, review

TEXT = "Either party may terminate on 30 days written notice. Fees remain payable after termination."


def corpus():
    manifest = {"documents": [{"id": "d1", "title": "Contract", "role": "agreement"}],
                "families": [{"id": "f1", "label": "Family", "split": "development", "document_ids": ["d1"]},
                             {"id": "f2", "label": "Held", "split": "evaluation", "document_ids": ["d1"]}]}
    cases = [
        {"id": "q1", "family_id": "f1", "document_ids": ["d1"], "category": "convenience", "question": "Who?",
         "answerability": "answerable", "expected_answer": "Either party.", "must_not_claim": ["Only one party."],
         "evidence": [{"document_id": "d1", "start": 0, "end": 53}]},
        {"id": "q2", "family_id": "f1", "document_ids": ["d1"], "category": "missing_information",
         "question": "Cure?", "answerability": "not_found", "expected_answer": "Not stated.",
         "must_not_claim": [], "evidence": []},
        {"id": "r1", "family_id": "f2", "document_ids": ["d1"], "category": "convenience", "question": "Held?",
         "answerability": "answerable", "expected_answer": "x", "must_not_claim": [], "evidence": []},
    ]
    return manifest, cases, {"d1": TEXT}


def write_run(root, run_id, model, rows, split="dev", provider="anthropic", prompt=qa.PROMPT_VERSION):
    run = root / run_id
    run.mkdir(parents=True)
    (run / "config.json").write_text(json.dumps({"run_id": run_id, "model": model, "split": split,
                                                 "provider": provider, "prompt_version": prompt}))
    (run / "scores.jsonl").write_text("".join(json.dumps(
        {"case_id": cid, "answerability_exact": exact, "evidence_recall": recall}) + "\n" for cid, _, exact, recall in rows))
    (run / "outputs.jsonl").write_text("".join(json.dumps(
        {"case_id": cid, "request_key": f"{model}-{cid}", "completion": {"error": None},
         "parsed": {"answerability": pred, "answer": "a", "explanation": "e",
                    "citations": [{"document_id": "d1", "quote": TEXT[:10], "start": 0, "end": 10,
                                   "valid": True, "match": "exact"}]}}) + "\n" for cid, pred, _, _ in rows))
    return run


def test_latest_runs_picks_newest_per_model_for_current_prompt(tmp_path):
    write_run(tmp_path, "1-old", "m-sonnet", [])
    write_run(tmp_path, "2-new", "m-sonnet", [])
    write_run(tmp_path, "3-oldprompt", "m-opus", [], prompt="v0")
    write_run(tmp_path, "4-replay", "m-haiku", [], provider="replay")
    write_run(tmp_path, "5-reserved", "m-haiku", [], split="reserved")
    assert [r["run_id"] for r in review.latest_runs(tmp_path)] == ["2-new"]


def test_state_flags_disagreements_first_and_excludes_other_split(tmp_path):
    manifest, cases, _ = corpus()
    write_run(tmp_path, "run", "m-sonnet", [("q1", "answerable", True, 1.0), ("q2", "answerable", False, None)])
    state = review.build_state(manifest, cases, review.latest_runs(tmp_path), tmp_path / "d.jsonl")
    assert [c["id"] for c in state["cases"]] == ["q2", "q1"]
    assert state["cases"][0]["reasons"] == ["1 of 1 models disagree with the label"]
    assert "text" not in json.dumps(state["cases"][0]["answers"][0]["citations"])
    assert TEXT not in json.dumps(state)


def keys_for(state):
    return {c["id"]: {a["request_key"]: a["run_id"] for a in c["answers"]} for c in state["cases"]}


def valid_payload(**over):
    return {"case_id": "q1", "label": {"verdict": "confirm"}, "evidence": "too_broad", "expected_answer": "ok",
            "grades": [{"request_key": "m-sonnet-q1", "grade": "partial", "violates": [0]}], "note": " fine ", **over}


def test_decision_round_trip_and_staleness(tmp_path):
    manifest, cases, _ = corpus()
    write_run(tmp_path, "run", "m-sonnet", [("q1", "answerable", True, 1.0)])
    path = tmp_path / "d.jsonl"
    state = review.build_state(manifest, cases, review.latest_runs(tmp_path), path)
    record = review.validate_decision(valid_payload(), {c["id"]: c for c in cases}, keys_for(state))
    assert record["grades"] == [{"run_id": "run", "request_key": "m-sonnet-q1", "grade": "partial",
                                 "violates_must_not_claim": [0]}]
    assert record["note"] == "fine" and record["label"] == {"verdict": "confirm", "answerability": None}
    review.append_decision(path, record)
    q1 = next(c for c in review.build_state(manifest, cases, [], path)["cases"] if c["id"] == "q1")
    assert q1["decision"]["evidence"] == "too_broad" and q1["stale"] is False
    cases[0]["expected_answer"] = "Edited."
    q1 = next(c for c in review.build_state(manifest, cases, [], path)["cases"] if c["id"] == "q1")
    assert q1["stale"] is True
    assert q1["changed"] == ["expected answer"]


@pytest.mark.parametrize("over,error", [
    ({"case_id": "nope"}, "Unknown case"),
    ({"label": {"verdict": "change", "answerability": "answerable"}}, "different answerability"),
    ({"label": {"verdict": "change", "answerability": "maybe"}}, "different answerability"),
    ({"evidence": "great"}, "Evidence verdict"),
    ({"grades": [{"request_key": "forged", "grade": "correct"}]}, "not shown"),
    ({"grades": [{"request_key": "m-sonnet-q1", "grade": "correct", "violates": [5]}]}, "out of range"),
    ({"note": "x" * 2001}, "Note"),
])
def test_invalid_decisions_rejected(tmp_path, over, error):
    manifest, cases, _ = corpus()
    write_run(tmp_path, "run", "m-sonnet", [("q1", "answerable", True, 1.0)])
    state = review.build_state(manifest, cases, review.latest_runs(tmp_path), tmp_path / "d.jsonl")
    with pytest.raises(ValueError, match=error):
        review.validate_decision(valid_payload(**over), {c["id"]: c for c in cases}, keys_for(state))


def test_promotion_needs_a_current_confirmation_of_label_span_and_answer(tmp_path):
    manifest, cases, _ = corpus()
    write_run(tmp_path, "run", "m-sonnet", [("q1", "answerable", True, 1.0)])
    path = tmp_path / "d.jsonl"
    keys = keys_for(review.build_state(manifest, cases, review.latest_runs(tmp_path), path))
    by_id = {c["id"]: c for c in cases}
    review.append_decision(path, review.validate_decision(valid_payload(), by_id, keys))  # evidence too_broad
    assert review.review_statuses(cases, review.latest_decisions(path))["q1"] == "agent_reviewed_draft"
    review.append_decision(path, review.validate_decision(valid_payload(evidence="ok"), by_id, keys))
    statuses = review.review_statuses(cases, review.latest_decisions(path))
    assert statuses == {"q1": "human_reviewed", "q2": "agent_reviewed_draft", "r1": "agent_reviewed_draft"}
    cases[0]["review_status"] = "human_reviewed"  # promotion itself does not make the decision stale
    assert review.review_statuses(cases, review.latest_decisions(path))["q1"] == "human_reviewed"
    cases[0]["evidence"] = [{"document_id": "d1", "start": 0, "end": 20}]  # a span edit does
    assert review.review_statuses(cases, review.latest_decisions(path))["q1"] == "agent_reviewed_draft"


def test_reserved_answers_stay_hidden_until_the_label_is_saved_blind(tmp_path):
    manifest, cases, _ = corpus()
    write_run(tmp_path, "res", "m-sonnet", [("r1", "not_found", False, 0.0)], split="reserved")
    runs = review.latest_runs(tmp_path, "reserved")
    path = tmp_path / "d.jsonl"
    (r1,) = review.build_state(manifest, cases, runs, path, "reserved")["cases"]
    assert r1["blind"] is True and r1["answers"] == [] and r1["reasons"] == [] and r1["priority"] == 0
    record = review.validate_decision({**valid_payload(case_id="r1", grades=[]), "evidence": "ok"},
                                      {c["id"]: c for c in cases}, {})
    review.append_decision(path, record)
    (r1,) = review.build_state(manifest, cases, runs, path, "reserved")["cases"]
    assert r1["blind"] is False and [a["model"] for a in r1["answers"]] == ["m-sonnet"]
    assert "1 of 1 models disagree with the label" in r1["reasons"]


# --- server -----------------------------------------------------------------------

def load_script():
    path = Path(__file__).resolve().parents[2] / "scripts/review_labels.py"
    spec = util.spec_from_file_location("review_labels", path)
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def server(tmp_path):
    manifest, cases, texts = corpus()
    write_run(tmp_path / "runs", "run", "m-sonnet", [("q1", "answerable", True, 1.0)])
    runs = review.latest_runs(tmp_path / "runs")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = load_script().make_handler(manifest, cases, texts, runs, "dev",
                                                           tmp_path / "d.jsonl", port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield port, tmp_path / "d.jsonl"
    httpd.shutdown()


def request(port, method, path, body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port)
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
    res = conn.getresponse()
    return res.status, res.read()


def test_server_serves_state_and_only_case_documents(server):
    port, _ = server
    status, body = request(port, "GET", "/api/state")
    assert status == 200 and json.loads(body)["cases"][0]["id"] == "q1"
    assert request(port, "GET", "/api/documents/d1")[0] == 200
    assert request(port, "GET", "/api/documents/other")[0] == 404


def test_server_write_requires_same_origin_json(server):
    port, path = server
    ok_headers = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
    assert request(port, "POST", "/api/decisions", valid_payload(),
                   {"Origin": "https://evil.example", "Content-Type": "application/json"})[0] == 403
    assert request(port, "POST", "/api/decisions", valid_payload(),
                   {"Origin": ok_headers["Origin"], "Content-Type": "text/plain"})[0] == 403
    assert request(port, "POST", "/api/decisions", valid_payload(evidence="bad"), ok_headers)[0] == 400
    assert not path.exists()
    assert request(port, "POST", "/api/decisions", valid_payload(), ok_headers)[0] == 200
    assert len(path.read_text().splitlines()) == 1

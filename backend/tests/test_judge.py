"""LLM judge: request contents, output validation, run files and calibration against human grades."""
import json

import pytest

from clausetrace.harness import judge
from clausetrace.harness.providers import Completion, ReplayProvider

TEXT = "Either party may terminate on 30 days written notice. Fees remain payable after termination."
CASE = {"id": "q1", "question": "Who may terminate?", "answerability": "answerable",
        "expected_answer": "Either party, on 30 days notice.", "must_not_claim": ["Only one party.", "No notice."],
        "evidence": [{"document_id": "d1", "start": 0, "end": 53}], "document_ids": ["d1"]}
CASE2 = {**CASE, "id": "q2"}


def answer(case_id, model, key):
    return {"run_id": f"run-{model}", "model": model, "case_id": case_id, "request_key": key,
            "parsed": {"answerability": "answerable", "answer": "Either party.", "explanation": "Clause 1.",
                       "citations": []}}


class Judge:
    name, model, settings = "anthropic", "claude-haiku-5-5", {"effort": "low", "max_tokens": 4000}

    def __init__(self, verdicts):
        self.verdicts = list(verdicts)

    def complete(self, request, key=None):
        grade, violated = self.verdicts.pop(0)
        out = {"rationale": "It quotes: " + TEXT[:20], "grade": grade, "violated_must_not_claim": violated}
        return Completion(out, None, self.model, 3, {"input_tokens": 100, "output_tokens": 20}, 0.0001)


def test_request_is_blind_to_the_model_and_carries_the_label():
    req = judge.build_request(CASE, {"d1": TEXT}, {"answerability": "answerable", "answer": "a", "explanation": "e"})
    body = json.loads(req["input"])
    assert body["reference"]["gold_evidence"] == [{"document_id": "d1", "text": TEXT[:53]}]
    assert body["reference"]["must_not_claim"][1] == {"index": 1, "claim": "No notice."}
    assert set(body["answer"]) == {"answerability", "answer", "explanation"}
    assert "haiku" not in req["input"] and "Fees remain payable" not in req["input"]


@pytest.mark.parametrize("output", [{"grade": "great", "violated_must_not_claim": [], "rationale": "r"},
                                    {"grade": "correct", "violated_must_not_claim": [2], "rationale": "r"},
                                    {"grade": "correct", "violated_must_not_claim": [], "rationale": None}])
def test_invalid_judge_output_is_rejected(output):
    with pytest.raises(ValueError):
        judge.parse(output, CASE)


def decisions():
    return {"q1": {"case_id": "q1", "grades": [{"request_key": "k1", "grade": "correct", "violates_must_not_claim": []},
                                               {"request_key": "k2", "grade": "partial", "violates_must_not_claim": [0]}]},
            "q2": {"case_id": "q2", "grades": [{"request_key": "k3", "grade": "correct", "violates_must_not_claim": []}]}}


def test_run_writes_text_free_grades_and_calibrates(tmp_path):
    answers = [answer("q1", "opus", "k1"), answer("q1", "haiku", "k2"), answer("q2", "sonnet", "k3")]
    provider = Judge([("correct", []), ("partial", [0]), ("partial", [1])])
    out, summary = judge.run_judge([CASE, CASE2], {"d1": TEXT}, answers, provider, judge_dir=tmp_path / "j",
                                   cache_dir=tmp_path / "c", corpus_version="v3", decisions=decisions(), max_usd=1,
                                   log=lambda *_: None)
    assert TEXT[:20] not in (out / "grades.jsonl").read_text() + (out / "summary.json").read_text()
    assert TEXT[:20] in (out / "outputs.jsonl").read_text()  # rationale kept locally only (git-ignored)
    cal = summary["calibration"]
    assert cal["n"] == 3 and cal["grade_agreement"] == pytest.approx(2 / 3, abs=1e-3)
    assert (cal["judge_also_not_correct"], cal["human_not_correct"]) == (1, 1)
    assert (cal["judge_false_alarms"], cal["human_correct"]) == (1, 2)
    assert cal["must_not_claim"] == {"human_ticks": 1, "judge_ticks": 2, "both": 1, "judge_only": 1, "human_only": 0}
    assert [d["case_id"] for d in cal["disagreements"]] == ["q2"]
    assert summary["per_model"]["sonnet"]["violation_rate"] == 1.0


def test_budget_cap_stops_before_the_next_call(tmp_path):
    answers = [answer("q1", "opus", "k1"), answer("q2", "sonnet", "k3")]
    _, summary = judge.run_judge([CASE, CASE2], {"d1": TEXT}, answers, Judge([("correct", [])] * 2),
                                 judge_dir=tmp_path / "j", cache_dir=tmp_path / "c", corpus_version="v3",
                                 decisions={}, max_usd=0.0001, log=lambda *_: None)
    assert summary["judged"] == 0 and summary["stopped"].startswith("Stopped before q1")


def test_replay_needs_every_judge_response_cached(tmp_path):
    replay = ReplayProvider(tmp_path / "c", "anthropic", "claude-haiku-5-5", {"effort": "low", "max_tokens": 4000})
    with pytest.raises(ValueError, match="no judge response for 1 of 1"):
        judge.run_judge([CASE], {"d1": TEXT}, [answer("q1", "opus", "k1")], replay, judge_dir=tmp_path / "j",
                        cache_dir=tmp_path / "c", corpus_version="v3", decisions={}, max_usd=1, log=lambda *_: None)
    assert not (tmp_path / "j").exists()

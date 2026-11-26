"""Committed-run reader and integrity checker."""
import json

import pytest

from clausetrace.harness import runner, runs
from clausetrace.harness.providers import Completion

TEXT = "Either party may terminate on 30 days written notice. Fees remain payable after termination."


def corpus():
    manifest = {"version": "v1", "documents": [{"id": "d1", "title": "Contract", "role": "agreement"}],
                "families": [{"id": "f1", "split": "development", "document_ids": ["d1"]}]}
    cases = [{"id": f"q{i}", "family_id": "f1", "document_ids": ["d1"], "category": "convenience",
              "question": f"Question {i}?", "answerability": "answerable", "expected_answer": "x",
              "evidence": [{"document_id": "d1", "start": 0, "end": 53}]} for i in range(5)]
    return manifest, cases, {"d1": TEXT}


class Provider:
    name, settings = "anthropic", {"effort": "low"}

    def __init__(self, model="claude-sonnet-5-5"):
        self.model = model

    def complete(self, request, key=None):
        out = {"answerability": "answerable", "answer": "a", "explanation": "e",
               "citations": [{"document_id": "d1", "quote": TEXT[:53]}]}
        return Completion(out, None, self.model, 5, {"input_tokens": 1, "output_tokens": 1}, 0.001)


def make_run(tmp_path, model="claude-sonnet-5-5", **kw):
    manifest, cases, texts = corpus()
    out, _ = runner.run_eval(manifest, cases, texts, Provider(model), runs_dir=tmp_path, record_cache=False,
                             log=lambda *_: None, label=model, **kw)
    (out / "outputs.jsonl").unlink()
    return out, cases


def test_clean_run_passes_and_is_current(tmp_path):
    out, cases = make_run(tmp_path)
    assert runs.check_runs(tmp_path, cases, "v1") == []
    view = runs.overview(tmp_path, cases)
    assert view["runs"][0]["current"] is True and view["runs"][0]["scores"]["q0"]["answerability_exact"] is True
    assert TEXT not in json.dumps(view)


def test_short_or_stopped_runs_are_not_current(tmp_path):
    make_run(tmp_path, limit=3)
    assert runs.current_run_ids(runs.load_runs(tmp_path)) == set()


def edit_json(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def edit_scores(path, change):
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    change(rows)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.mark.parametrize("tamper,expected", [
    (lambda d: (d / "summary.json").unlink(), "missing summary.json"),
    (lambda d: edit_json(d / "summary.json", lambda s: s["metrics"]["answerability_accuracy"].update(mean=0.5)),
     "answerability_accuracy in summary does not match"),
    (lambda d: edit_scores(d / "scores.jsonl", lambda r: r[0].update(quote=TEXT)), "unexpected fields ['quote']"),
    (lambda d: edit_scores(d / "scores.jsonl", lambda r: r[0].update(error="x" * 400)), "error message is too long"),
    (lambda d: edit_scores(d / "scores.jsonl", lambda r: r[0].update(case_id="zz")), "unknown case zz"),
    (lambda d: edit_scores(d / "scores.jsonl", lambda r: r[0].update(gold_answerability="not_found")),
     "gold label differs"),
])
def test_tampered_runs_are_reported(tmp_path, tamper, expected):
    out, cases = make_run(tmp_path)
    tamper(out)
    assert any(expected in p for p in runs.check_runs(tmp_path, cases, "v1"))


def test_label_changes_in_a_new_corpus_version_do_not_fail_old_runs(tmp_path):
    out, cases = make_run(tmp_path)
    cases[0]["answerability"] = "not_found"
    assert runs.check_runs(tmp_path, cases, "v2") == []


def test_current_set_prefers_the_current_corpus_and_counts_cache_rescores(tmp_path):
    old, _ = make_run(tmp_path, corpus_version="v1")
    new, cases = make_run(tmp_path, corpus_version="v2")
    edit_scores(new / "scores.jsonl", lambda rows: [r.update(cached=True) for r in rows])
    loaded = runs.load_runs(tmp_path)
    assert runs.current_run_ids(loaded, "v2") == {new.name}
    assert runs.current_run_ids(loaded, "v1") == {old.name}
    view = {r["run_id"]: r for r in runs.overview(tmp_path, cases, "v2")["runs"]}
    assert view[new.name]["replay"] is True and view[old.name]["replay"] is False


def test_replay_with_mismatched_settings_refuses_before_writing_a_run(tmp_path):
    from clausetrace.harness.providers import ReplayProvider
    manifest, cases, texts = corpus()
    replay = ReplayProvider(tmp_path / "cache", "anthropic", "claude-sonnet-5-5", {"effort": "medium"})
    with pytest.raises(ValueError, match="no recorded response for 5 of 5"):
        runner.run_eval(manifest, cases, texts, replay, runs_dir=tmp_path / "runs", log=lambda *_: None)
    assert not (tmp_path / "runs").exists()

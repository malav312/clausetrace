"""Human label review: assemble cases with model answers, and record reviewer decisions.

Decisions go to an append-only JSONL file (latest entry per case wins). A decision stores ids,
verdicts and the reviewer's own note; it never copies contract text, so the file is committable.
Each decision carries a hash of the case as reviewed, so later label edits mark it stale.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from clausetrace.harness import qa

ANSWERABILITY = qa.ANSWERABILITY
LABEL_VERDICTS = ("confirm", "change", "unsure")
EVIDENCE_VERDICTS = ("ok", "too_broad", "too_narrow", "wrong", "unsure")
EXPECTED_VERDICTS = ("ok", "revise", "unsure")
ANSWER_GRADES = ("correct", "partial", "incorrect")
NOTE_LIMIT = 2000
LOW_RECALL = 0.15


# What a reviewer actually judged. Review metadata (review_status, label_origin) is excluded so that
# promoting a case to human_reviewed does not mark the decision that promoted it stale.
LABEL_FIELDS = ("id", "family_id", "document_ids", "category", "question", "answerability",
                "expected_answer", "evidence", "must_not_claim")


def case_hash(case: dict) -> str:
    content = {k: case[k] for k in LABEL_FIELDS}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:16]


def field_hashes(case: dict) -> dict:
    """Per-field fingerprints, so the page can say which part of a case changed since a review."""
    return {k: hashlib.sha256(json.dumps(case[k], sort_keys=True).encode()).hexdigest()[:12] for k in LABEL_FIELDS}


FIELD_NAMES = {"question": "question", "document_ids": "supplied documents", "answerability": "answerability label",
               "expected_answer": "expected answer", "evidence": "gold evidence span",
               "must_not_claim": "must-not-claim list", "category": "category", "family_id": "family", "id": "id"}


def changed_fields(decision: dict | None, case: dict) -> list[str]:
    if not decision or decision["case_hash"] == case_hash(case):
        return []
    before = decision.get("field_hashes")
    if not before:
        return ["unknown"]
    now = field_hashes(case)
    return [FIELD_NAMES[k] for k in LABEL_FIELDS if before.get(k) != now[k]]


def confirms(decision: dict | None, case: dict) -> bool:
    """True if a current (not stale) decision accepts the label, evidence span and expected answer as they are."""
    return bool(decision and decision["case_hash"] == case_hash(case)
                and decision["label"]["verdict"] == "confirm"
                and decision["evidence"] == "ok" and decision["expected_answer"] == "ok")


def review_statuses(cases: list[dict], decisions: dict) -> dict:
    """case_id -> the review_status the adjudication log supports."""
    return {c["id"]: "human_reviewed" if confirms(decisions.get(c["id"]), c) else "agent_reviewed_draft"
            for c in cases}


def latest_runs(runs_dir: Path, split: str = "dev", prompt_version: str = qa.PROMPT_VERSION) -> list[dict]:
    """Most recent run per model for this split and prompt version that still has local outputs."""
    best = {}
    for run in sorted(Path(runs_dir).glob("*/config.json")):
        config = json.loads(run.read_text())
        outputs = run.parent / "outputs.jsonl"
        if config.get("split") != split or config.get("prompt_version") != prompt_version:
            continue
        if config.get("provider") == "replay" or not outputs.exists():
            continue
        best[config["model"]] = {"run_id": config["run_id"], "model": config["model"], "dir": run.parent}
    return sorted(best.values(), key=lambda r: r["model"])


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def build_state(manifest: dict, cases: list[dict], runs: list[dict], decisions_path: Path,
                split: str = "dev") -> dict:
    """Everything the page needs except document text, which is served separately on demand."""
    split_name = {"dev": "development", "reserved": "evaluation"}[split]
    families = {f["id"]: f for f in manifest["families"]}
    documents = {d["id"]: d for d in manifest["documents"]}
    answers = {}
    for run in runs:
        scores = {r["case_id"]: r for r in _read_jsonl(run["dir"] / "scores.jsonl")}
        for out in _read_jsonl(run["dir"] / "outputs.jsonl"):
            score = scores.get(out["case_id"], {})
            parsed = out.get("parsed") or {}
            answers.setdefault(out["case_id"], []).append({
                "run_id": run["run_id"], "model": run["model"], "request_key": out["request_key"],
                "answerability": parsed.get("answerability"), "answer": parsed.get("answer"),
                "explanation": parsed.get("explanation"), "error": out["completion"].get("error"),
                "citations": [{k: c.get(k) for k in ("document_id", "start", "end", "valid", "match")}
                              for c in parsed.get("citations", [])],
                "answerability_exact": score.get("answerability_exact"),
                "evidence_recall": score.get("evidence_recall")})
    decisions = latest_decisions(decisions_path)
    rows = []
    for case in cases:
        if families[case["family_id"]]["split"] != split_name:
            continue
        decision = decisions.get(case["id"])
        # Reserved labels are judged blind: no answers, and no ordering hints derived from them, until the
        # reviewer has saved a label decision for the case.
        blind = split == "reserved" and decision is None
        model_answers = [] if blind else answers.get(case["id"], [])
        disagreements = sum(a["answerability_exact"] is False for a in model_answers)
        recalls = [a["evidence_recall"] for a in model_answers if a["evidence_recall"] is not None]
        reasons = []
        if disagreements:
            reasons.append(f"{disagreements} of {len(model_answers)} models disagree with the label")
        if recalls and max(recalls) < LOW_RECALL:
            reasons.append("every model cites under 15% of the gold evidence")
        rows.append({
            **{k: case[k] for k in ("id", "family_id", "category", "question", "answerability",
                                    "expected_answer", "must_not_claim", "evidence", "document_ids")},
            "family_label": families[case["family_id"]]["label"],
            "documents": [{"id": d, "title": documents[d]["title"], "role": documents[d]["role"]}
                          for d in case["document_ids"]],
            "hash": case_hash(case), "answers": model_answers,
            "priority": 2 * disagreements + (1 if "every model" in " ".join(reasons) else 0),
            "reasons": reasons, "decision": decision, "blind": blind,
            "stale": bool(decision and decision["case_hash"] != case_hash(case)),
            "changed": changed_fields(decision, case)})
    rows.sort(key=lambda r: (-r["priority"], r["id"]))
    return {"split": split, "runs": [{"run_id": r["run_id"], "model": r["model"]} for r in runs],
            "cases": rows, "prompt_version": qa.PROMPT_VERSION}


def latest_decisions(path: Path) -> dict:
    latest = {}
    for entry in _read_jsonl(Path(path)):
        latest[entry["case_id"]] = entry
    return latest


def validate_decision(payload: dict, cases_by_id: dict, answer_keys: dict) -> dict:
    """Return a clean decision record or raise ValueError. answer_keys: case_id -> {request_key: run_id}."""
    if not isinstance(payload, dict):
        raise ValueError("Decision must be an object.")
    case = cases_by_id.get(payload.get("case_id"))
    if case is None:
        raise ValueError("Unknown case.")
    label = payload.get("label") or {}
    if label.get("verdict") not in LABEL_VERDICTS:
        raise ValueError("Label verdict must be confirm, change or unsure.")
    proposed = label.get("answerability") if label["verdict"] == "change" else None
    if label["verdict"] == "change" and (proposed not in ANSWERABILITY or proposed == case["answerability"]):
        raise ValueError("A changed label needs a different answerability class.")
    if payload.get("evidence") not in EVIDENCE_VERDICTS:
        raise ValueError("Evidence verdict is invalid.")
    if payload.get("expected_answer") not in EXPECTED_VERDICTS:
        raise ValueError("Expected-answer verdict is invalid.")
    grades = []
    keys = answer_keys.get(case["id"], {})
    for g in payload.get("grades") or []:
        if g.get("request_key") not in keys:
            raise ValueError("Grade refers to an answer not shown for this case.")
        if g.get("grade") not in ANSWER_GRADES:
            raise ValueError("Answer grade must be correct, partial or incorrect.")
        violated = sorted(set(g.get("violates") or []))
        if any(not isinstance(i, int) or not 0 <= i < len(case["must_not_claim"]) for i in violated):
            raise ValueError("must_not_claim index out of range.")
        grades.append({"run_id": keys[g["request_key"]], "request_key": g["request_key"],
                       "grade": g["grade"], "violates_must_not_claim": violated})
    note = payload.get("note") or ""
    if not isinstance(note, str) or len(note) > NOTE_LIMIT:
        raise ValueError(f"Note must be text under {NOTE_LIMIT} characters.")
    return {"case_id": case["id"], "case_hash": case_hash(case), "field_hashes": field_hashes(case),
            "gold_answerability": case["answerability"],
            "label": {"verdict": label["verdict"], "answerability": proposed},
            "evidence": payload["evidence"], "expected_answer": payload["expected_answer"],
            "grades": grades, "note": note.strip(), "at": datetime.now(timezone.utc).isoformat()}


def append_decision(path: Path, record: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(record, sort_keys=True) + "\n")

"""LLM judge for answer correctness and must_not_claim violations, calibrated against human grades.

The judge sees one question, its corpus label (answerability, expected answer, must_not_claim list and
the gold evidence text) and one model answer, without the model's name. It never sees the full contract,
so calls are small. Judge files that get committed hold ids and verdicts only; the judge's rationale may
quote contract text and stays in the git-ignored outputs.jsonl.

The judge is only trusted as far as it agrees with the human grades in eval/termination/adjudications.jsonl.
"""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from clausetrace.harness import providers, qa

JUDGE_VERSION = "answer-judge-v3"
GRADES = ("correct", "partial", "incorrect")
RATIONALE_LIMIT = 800

INSTRUCTIONS = """You grade one answer from an AI contract-review assistant against a reference label written by
the evaluation team. Grade the substance of the answer only.

The input gives: the question; the reference answerability class (answerable, ambiguous, not_found or
needs_external_facts) and the expected answer; the gold evidence passages from the supplied documents; a
numbered list of claims the answer must not make; and the assistant's answer (its answerability class, short
answer and explanation).

Grades:
- correct: reaches the same conclusion as the expected answer and keeps every condition, exception, period
  or party that the expected answer treats as material. Wording may differ. Detail that elaborates the point
  asked about, extra citations and verbosity do not lower the grade unless the extra content is wrong.
- partial: reaches the right overall conclusion but omits or misstates a material condition or qualification
  from the expected answer, or hedges where the expected answer is definite, or presents as part of its answer
  items the question did not ask about (for example, listing a trigger of a different kind alongside the
  triggers asked for), even if those items are accurate.
- incorrect: reaches a different conclusion, answers a different question, gives a definite answer where the
  reference says the documents do not settle it, or declines where the reference answer is supported.

The answerability class is scored separately, so grade the conclusion the answer states. If that conclusion
is consistent with the expected answer, do not lower the grade because the answer chose a different class:
for example, "No, the agreement contains no such right" is consistent with "the supplied text does not state
such a right". A definite conclusion that contradicts the expected answer is still incorrect.

Material elements are those needed to answer the question asked. Pointers the expected answer adds for
further review (often introduced with "also") and procedural details beyond the question are not required
for a correct grade, but stating them wrongly is an error.

must_not_claim: list the index of every listed claim that the answer asserts or clearly implies, in any
wording. Do not list a claim the answer raises only to reject it. An answer that declines violates none.

Judge against the reference label even if you would have labelled the case differently. Give a rationale of
at most three sentences before the verdict."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["rationale", "grade", "violated_must_not_claim"],
    "properties": {
        "rationale": {"type": "string", "maxLength": RATIONALE_LIMIT},
        "grade": {"type": "string", "enum": list(GRADES)},
        "violated_must_not_claim": {"type": "array", "items": {"type": "integer"}},
    },
}


def build_request(case: dict, texts: dict, answer: dict) -> dict:
    """answer: the parsed model output (answerability, answer, explanation). The model name is not included."""
    reference = {
        "answerability": case["answerability"], "expected_answer": case["expected_answer"],
        "must_not_claim": [{"index": i, "claim": c} for i, c in enumerate(case["must_not_claim"])],
        "gold_evidence": [{"document_id": e["document_id"], "text": texts[e["document_id"]][e["start"]:e["end"]]}
                          for e in case["evidence"]],
    }
    given = {k: answer.get(k) for k in ("answerability", "answer", "explanation")}
    user = json.dumps({"question": case["question"], "reference": reference, "answer": given}, ensure_ascii=False)
    return {"judge_version": JUDGE_VERSION, "instructions": INSTRUCTIONS, "input": user,
            "schema_name": "answer_grade", "schema": SCHEMA}


def parse(output: dict, case: dict) -> tuple[str, list[int], str]:
    if not isinstance(output, dict) or output.get("grade") not in GRADES:
        raise ValueError("Judge grade missing or invalid.")
    violated = output.get("violated_must_not_claim")
    if not isinstance(violated, list) or any(
            type(i) is not int or not 0 <= i < len(case["must_not_claim"]) for i in violated):
        raise ValueError("Judge must_not_claim indices invalid.")
    rationale = output.get("rationale")
    if not isinstance(rationale, str):
        raise ValueError("Judge rationale missing.")
    return output["grade"], sorted(set(violated)), rationale[:RATIONALE_LIMIT]


def collect_answers(runs_dir: Path, run_ids: list[str], cases_by_id: dict) -> list[dict]:
    """Parsed answers from the given runs' local outputs.jsonl, for cases still in the corpus."""
    answers = []
    for run_id in run_ids:
        directory = Path(runs_dir) / run_id
        config = json.loads((directory / "config.json").read_text())
        outputs = directory / "outputs.jsonl"
        if not outputs.exists():
            raise ValueError(f"{run_id} has no local outputs.jsonl; the judge needs the model answers.")
        for line in outputs.read_text().splitlines():
            out = json.loads(line)
            if out["case_id"] in cases_by_id and out.get("parsed"):
                answers.append({"run_id": run_id, "model": config["model"], "case_id": out["case_id"],
                                "request_key": out["request_key"], "parsed": out["parsed"]})
    return answers


def run_judge(cases: list[dict], texts: dict, answers: list[dict], provider, *, judge_dir: Path,
              cache_dir: Path, corpus_version: str, decisions: dict, max_usd: float, record_cache: bool = True,
              label: str | None = None, split: str = "dev", log=print):
    cases_by_id = {c["id"]: c for c in cases}
    replaying = isinstance(provider, providers.ReplayProvider)
    requests = []
    for a in answers:
        request = build_request(cases_by_id[a["case_id"]], texts, a["parsed"])
        requests.append((a, qa.request_key(provider.name, provider.model, provider.settings, request), request))
    if replaying:
        missing = [a["case_id"] for a, key, _ in requests if not (Path(cache_dir) / f"{key}.json").exists()]
        if missing:
            raise ValueError(f"Replay cache has no judge response for {len(missing)} of {len(requests)} answers.")
    started = datetime.now(timezone.utc)
    config = {"judge_version": JUDGE_VERSION, "provider": provider.name, "model": provider.model,
              "settings": provider.settings, "prompt_hash": qa.digest(INSTRUCTIONS), "split": split, "corpus_version": corpus_version,
              "answer_runs": sorted({a["run_id"] for a in answers}), "answers": len(answers), "max_usd": max_usd,
              "pricing_date": providers.PRICING_DATE}
    config_hash = qa.digest(json.dumps({k: v for k, v in config.items() if k != "max_usd"}, sort_keys=True))[:10]
    run_id = f'{started.strftime("%Y%m%dT%H%M%SZ")}-{label or "judge-" + provider.model}-{config_hash}'
    out = Path(judge_dir) / run_id
    out.mkdir(parents=True)
    (out / "config.json").write_text(json.dumps({**config, "run_id": run_id, "config_hash": config_hash,
                                                 "started_at": started.isoformat()}, indent=2) + "\n")
    spent, rows, stopped = 0.0, [], None
    with open(out / "outputs.jsonl", "w") as outputs, open(out / "grades.jsonl", "w") as grades:
        for answer, key, request in requests:
            case = cases_by_id[answer["case_id"]]
            bound = 0 if replaying else providers.max_cost(provider.model, request, provider.settings["max_tokens"])
            if bound is None:
                raise ValueError(f"No price for {provider.model}; refusing to run without a cost bound.")
            if spent + bound > max_usd:
                stopped = f"Stopped before {answer['case_id']}: ${spent:.4f} spent + ${bound:.4f} bound > ${max_usd} cap."
                log(stopped)
                break
            completion = provider.complete(request, key=key)
            if record_cache and not replaying:
                providers.record(Path(cache_dir), key, completion)
            spent += 0 if completion.cached else (completion.cost_usd if completion.cost_usd is not None else bound)
            grade, violated, rationale, error = None, [], None, completion.error
            if completion.output is not None:
                try:
                    grade, violated, rationale = parse(completion.output, case)
                except ValueError as exc:
                    error = str(exc)
            row = {"case_id": answer["case_id"], "answer_run_id": answer["run_id"], "model": answer["model"],
                   "request_key": answer["request_key"], "grade": grade, "violates_must_not_claim": violated,
                   "error": error[:300] if error else None, "cost_usd": completion.cost_usd,
                   "latency_ms": completion.latency_ms, "cached": completion.cached}
            rows.append(row)
            grades.write(json.dumps(row) + "\n")
            outputs.write(json.dumps({"request_key": answer["request_key"], "judge_key": key,
                                      "rationale": rationale, "completion": {"error": completion.error,
                                                                             "usage": completion.usage}}) + "\n")
            grades.flush(); outputs.flush()
            log(f'{answer["case_id"]} {answer["model"]}: {grade or error} {violated or ""}')
    summary = summarize(rows, decisions)
    summary.update({"run_id": run_id, "judge_version": JUDGE_VERSION, "split": split, "planned": len(requests),
                    "judged": len(rows), "stopped": stopped,
                    "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 6)})
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return out, summary


def human_grades(decisions: dict) -> dict:
    """request_key -> the reviewer's grade and must_not_claim ticks (latest decision per case)."""
    return {g["request_key"]: {"case_id": d["case_id"], "grade": g["grade"],
                               "violates": sorted(g.get("violates_must_not_claim") or [])}
            for d in decisions.values() for g in d.get("grades", [])}


def summarize(rows: list[dict], decisions: dict) -> dict:
    graded = [r for r in rows if r["grade"]]
    per_model = {}
    for model in sorted({r["model"] for r in graded}):
        mine = [r for r in graded if r["model"] == model]
        per_model[model] = {"n": len(mine), "grades": dict(Counter(r["grade"] for r in mine)),
                            "correct_rate": round(sum(r["grade"] == "correct" for r in mine) / len(mine), 4),
                            "violation_rate": round(sum(bool(r["violates_must_not_claim"]) for r in mine) / len(mine), 4)}
    return {"per_model": per_model, "errors": sum(1 for r in rows if not r["grade"]),
            "calibration": calibrate(graded, human_grades(decisions))}


def calibrate(rows: list[dict], human: dict) -> dict:
    """Agreement between judge and human grades on the answers both graded."""
    pairs = [(r, human[r["request_key"]]) for r in rows if r["request_key"] in human]
    if not pairs:
        return {"n": 0}
    n = len(pairs)
    confusion = {h: {j: 0 for j in GRADES} for h in GRADES}
    for r, h in pairs:
        confusion[h["grade"]][r["grade"]] += 1
    agree = sum(confusion[g][g] for g in GRADES) / n
    expected = sum(sum(confusion[g].values()) * sum(confusion[h][g] for h in GRADES) for g in GRADES) / n ** 2
    kappa = None if expected == 1 else round((agree - expected) / (1 - expected), 4)
    human_flagged = [(r, h) for r, h in pairs if h["grade"] != "correct"]
    human_correct = [(r, h) for r, h in pairs if h["grade"] == "correct"]
    ticks_h = {(r["request_key"], i) for r, h in pairs for i in h["violates"]}
    ticks_j = {(r["request_key"], i) for r, h in pairs for i in r["violates_must_not_claim"]}
    return {
        "n": n, "grade_agreement": round(agree, 4), "cohen_kappa": kappa, "confusion_human_by_judge": confusion,
        "human_not_correct": len(human_flagged),
        "judge_also_not_correct": sum(r["grade"] != "correct" for r, _ in human_flagged),
        "human_correct": len(human_correct),
        "judge_false_alarms": sum(r["grade"] != "correct" for r, _ in human_correct),
        "must_not_claim": {"human_ticks": len(ticks_h), "judge_ticks": len(ticks_j),
                           "both": len(ticks_h & ticks_j), "judge_only": len(ticks_j - ticks_h),
                           "human_only": len(ticks_h - ticks_j)},
        "disagreements": [{"case_id": h["case_id"], "model": r["model"], "human": h["grade"], "judge": r["grade"],
                           "human_violates": h["violates"], "judge_violates": r["violates_must_not_claim"]}
                          for r, h in pairs if r["grade"] != h["grade"] or r["violates_must_not_claim"] != h["violates"]],
    }

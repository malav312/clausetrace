"""Read and check committed eval runs. Works from the text-free run files only (config, scores,
summary), so it runs without the CUAD download, API keys or the git-ignored outputs."""
import json
from pathlib import Path

from clausetrace.harness import qa, scorers

REQUIRED = ("config.json", "scores.jsonl", "summary.json")
SCORE_FIELDS = ("case_id", "gold_answerability", "pred_answerability", "answerability_exact", "outcome",
                "evidence_recall", "evidence_precision", "citation_integrity")
# Keys a scores row may carry. Anything else (in particular free text) fails the check.
ALLOWED_SCORE_KEYS = set(SCORE_FIELDS) | {
    "family_id", "category", "error", "citation_count", "citation_exact_rate", "evidence_hit",
    "cost_usd", "latency_ms", "usage", "cached"}
ERROR_LIMIT = 300  # provider/parse error messages are short; long text would suggest leaked content


def _jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def load_runs(runs_dir: Path) -> list[dict]:
    runs = []
    for directory in sorted(Path(runs_dir).iterdir()) if Path(runs_dir).exists() else []:
        if not all((directory / name).exists() for name in REQUIRED):
            continue
        config = json.loads((directory / "config.json").read_text())
        summary = json.loads((directory / "summary.json").read_text())
        runs.append({"dir": directory, "config": config, "summary": summary,
                     "scores": _jsonl(directory / "scores.jsonl")})
    return runs


def is_replay(run: dict) -> bool:
    """A re-score from the response cache: every case was served from cache, so it cost nothing."""
    return bool(run["scores"]) and all(r.get("cached") for r in run["scores"])


def current_run_ids(runs: list[dict], corpus_version: str | None = None, split: str = "dev") -> set[str]:
    """Per model, the latest complete dev run on the current prompt and scorer, preferring runs scored
    against the current corpus version. A replay counts: it re-scores the same answers on newer labels."""
    best = {}
    for run in runs:
        c, s = run["config"], run["summary"]
        if (c.get("split") == split and not s.get("stopped")
                and c.get("prompt_version") == qa.PROMPT_VERSION
                and s.get("scorer_version") == scorers.SCORER_VERSION
                and s.get("cases") == s.get("planned_cases") and s.get("cases", 0) > 3):
            rank = (c.get("corpus_version") == corpus_version, c.get("started_at") or "", c["run_id"])
            if c["model"] not in best or rank > best[c["model"]][0]:
                best[c["model"]] = (rank, c["run_id"])
    return {run_id for _, run_id in best.values()}


def overview(runs_dir: Path, cases: list[dict], corpus_version: str | None = None) -> dict:
    """API payload for the Evals view: run summaries, per-case scores and case metadata."""
    runs = load_runs(runs_dir)
    current = current_run_ids(runs, corpus_version)
    case_meta = {c["id"]: {k: c.get(k) for k in ("question", "category", "answerability", "family_id",
                                                 "expected_answer", "review_status")}
                 for c in cases}
    out = []
    for run in runs:
        c, s = run["config"], run["summary"]
        out.append({
            "run_id": c["run_id"], "model": c["model"], "provider": c["provider"], "split": c["split"],
            "effort": (c.get("settings") or {}).get("effort"), "prompt_version": c.get("prompt_version"),
            "scorer_version": s.get("scorer_version"), "corpus_version": c.get("corpus_version"),
            "started_at": c.get("started_at"), "cases": s.get("cases"), "planned_cases": s.get("planned_cases"),
            "cost_usd": s.get("cost_usd"), "mean_latency_ms": s.get("mean_latency_ms"),
            "metrics": s.get("metrics", {}), "outcomes": s.get("outcomes", {}), "stopped": s.get("stopped"),
            "current": c["run_id"] in current, "replay": is_replay(run),
            "scores": {r["case_id"]: {k: r.get(k) for k in SCORE_FIELDS if k != "case_id"} for r in run["scores"]}})
    out.sort(key=lambda r: r["started_at"] or "", reverse=True)
    return {"runs": out, "cases": case_meta, "prompt_version": qa.PROMPT_VERSION,
            "scorer_version": scorers.SCORER_VERSION, "corpus_version": corpus_version,
            "labels": "Scores measure agreement with the corpus labels, not legal accuracy. Human-reviewed "
                      "labels were confirmed by one reviewer; the rest are agent-reviewed drafts."}


def check_runs(runs_dir: Path, cases: list[dict], corpus_version: str) -> list[str]:
    """Integrity problems in committed runs: missing files, unknown cases, stray text fields,
    summaries that do not match their scores, or committed model outputs."""
    problems = []
    known = {c["id"]: c for c in cases}
    for directory in sorted(Path(runs_dir).iterdir()) if Path(runs_dir).exists() else []:
        if not directory.is_dir():
            continue
        name = directory.name
        missing = [f for f in REQUIRED if not (directory / f).exists()]
        if missing:
            problems.append(f"{name}: missing {', '.join(missing)}")
            continue
        try:
            config = json.loads((directory / "config.json").read_text())
            summary = json.loads((directory / "summary.json").read_text())
            rows = _jsonl(directory / "scores.jsonl")
        except json.JSONDecodeError as exc:
            problems.append(f"{name}: invalid JSON ({exc.msg})")
            continue
        if config.get("run_id") != name or summary.get("run_id") != name:
            problems.append(f"{name}: run_id does not match the directory")
        ids = [r.get("case_id") for r in rows]
        if ids != config.get("case_ids", [])[:len(ids)]:
            problems.append(f"{name}: scored cases differ from the configured case order")
        for r in rows:
            if r.get("case_id") not in known:
                problems.append(f"{name}: unknown case {r.get('case_id')}")
            elif r.get("gold_answerability") != known[r["case_id"]]["answerability"] \
                    and config.get("corpus_version") == corpus_version:
                problems.append(f"{name}: {r['case_id']} gold label differs from the current corpus")
            extra = set(r) - ALLOWED_SCORE_KEYS
            if extra:
                problems.append(f"{name}: {r.get('case_id')} has unexpected fields {sorted(extra)}")
            if r.get("error") is not None and (not isinstance(r["error"], str) or len(r["error"]) > ERROR_LIMIT):
                problems.append(f"{name}: {r.get('case_id')} error message is too long")
        if summary.get("cases") != len(rows):
            problems.append(f"{name}: summary counts {summary.get('cases')} cases, scores has {len(rows)}")
        if summary.get("scorer_version") == scorers.SCORER_VERSION and rows:
            recomputed = scorers.summarize(rows)
            for metric, ci in recomputed["metrics"].items():
                stored = summary.get("metrics", {}).get(metric, {})
                if stored.get("mean") != ci["mean"] or stored.get("n") != ci["n"]:
                    problems.append(f"{name}: {metric} in summary does not match its scores")
            if summary.get("outcomes") != recomputed["outcomes"]:
                problems.append(f"{name}: outcomes in summary do not match its scores")
        if (directory / "outputs.jsonl").exists() and _is_tracked(directory / "outputs.jsonl"):
            problems.append(f"{name}: outputs.jsonl is committed; it quotes contract text")
    return problems


def _is_tracked(path: Path) -> bool:
    import subprocess
    result = subprocess.run(["git", "ls-files", "--error-unmatch", str(path)], cwd=path.parent,
                            capture_output=True)
    return result.returncode == 0

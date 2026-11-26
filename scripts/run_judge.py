#!/usr/bin/env python3
"""Grade model answers with an LLM judge and measure its agreement with the human grades.

Judges the answers of the current runs for a split (latest complete run per model on the current prompt
and scorer, preferring the current corpus); their local outputs.jsonl must exist. Writes eval/judge/<id>/ with
config.json, grades.jsonl and summary.json (ids and verdicts only) and a git-ignored outputs.jsonl
holding the judge's rationales.

Examples:
  run_judge.py --model claude-haiku-5-5 --limit 5 --max-usd 0.05     # small paid smoke test
  run_judge.py --model claude-haiku-5-5 --max-usd 0.20
  run_judge.py --replay --model claude-haiku-5-5                       # free, from the response cache
  run_judge.py --split reserved --model claude-haiku-5-5               # reserved answers (after blind review)
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.corpus import load_corpus, validate_corpus
from clausetrace.harness import judge, providers, review, runs
from clausetrace.harness.runner import CACHE_DIR, RUNS_DIR

JUDGE_DIR = ROOT / "eval/judge"
DECISIONS = ROOT / "eval/termination/adjudications.jsonl"
MAX_TOKENS = 4000  # rationale of a few sentences plus a verdict; keeps the preflight cost bound tight


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default="claude-haiku-5-5")
    p.add_argument("--effort", choices=["low", "medium", "high"], default="low")
    p.add_argument("--replay", action="store_true", help="Serve judge responses from the local cache (free).")
    p.add_argument("--split", choices=["dev", "reserved"], default="dev")
    p.add_argument("--cases", nargs="*", help="Only these case ids.")
    p.add_argument("--limit", type=int, help="Judge at most this many answers.")
    p.add_argument("--max-usd", type=float, default=0.20, help="Hard cap on estimated spend for this run.")
    p.add_argument("--label")
    args = p.parse_args()
    if not 0 < args.max_usd <= 2:
        raise SystemExit("--max-usd must be between 0 and 2.")

    manifest, cases, texts = load_corpus()
    errors = validate_corpus(manifest, cases, texts)
    if errors:
        raise SystemExit("Corpus invalid: " + "; ".join(errors[:5]))
    lock = json.loads((ROOT / "eval/termination/freeze.json").read_text())
    for name, expected in lock["files"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"{name} differs from the frozen corpus lock; version it before judging.")

    current = sorted(runs.current_run_ids(runs.load_runs(RUNS_DIR), lock["version"], args.split))
    split_name = {"dev": "development", "reserved": "evaluation"}[args.split]
    families = {f["id"] for f in manifest["families"] if f["split"] == split_name}
    cases_by_id = {c["id"]: c for c in cases if c["family_id"] in families}
    try:
        answers = judge.collect_answers(RUNS_DIR, current, cases_by_id)
    except ValueError as exc:
        raise SystemExit(str(exc))
    if args.cases:
        answers = [a for a in answers if a["case_id"] in set(args.cases)]
    answers = answers[:args.limit] if args.limit else answers
    if not answers:
        raise SystemExit("No answers to judge.")

    live = providers.AnthropicProvider(args.model, args.effort, max_tokens=MAX_TOKENS)
    provider = (providers.ReplayProvider(CACHE_DIR, live.name, live.model, live.settings) if args.replay else live)
    try:
        out, summary = judge.run_judge(list(cases_by_id.values()), texts, answers, provider, judge_dir=JUDGE_DIR,
                                       cache_dir=CACHE_DIR, corpus_version=lock["version"],
                                       decisions=review.latest_decisions(DECISIONS), max_usd=args.max_usd,
                                       label=args.label or f"judge-{args.split}-{args.model}", split=args.split)
    except ValueError as exc:
        raise SystemExit(str(exc))
    cal = summary["calibration"]
    print(f"\nJudge run {summary['run_id']}: {summary['judged']}/{summary['planned']} answers, "
          f"${summary['cost_usd']:.4f}, {summary['errors']} error(s)")
    for model, s in summary["per_model"].items():
        print(f"  {model:20} correct {s['correct_rate']:.2f}  violations {s['violation_rate']:.2f}  {s['grades']}")
    if cal.get("n"):
        print(f"  vs human grades (n={cal['n']}): agreement {cal['grade_agreement']:.2f}, kappa {cal['cohen_kappa']}, "
              f"caught {cal['judge_also_not_correct']}/{cal['human_not_correct']} human non-correct, "
              f"false alarms {cal['judge_false_alarms']}/{cal['human_correct']}, must_not_claim {cal['must_not_claim']}")
    print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

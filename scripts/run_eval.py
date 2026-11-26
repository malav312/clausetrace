#!/usr/bin/env python3
"""Run the question-level termination eval and write a versioned run under eval/runs/.

Examples:
  run_eval.py --provider anthropic --model claude-haiku-5-5 --limit 3 --max-usd 0.10
  run_eval.py --provider anthropic --model claude-opus-5-5 --max-usd 3
  run_eval.py --provider replay --replay-of anthropic --model claude-opus-5-5   # free, from cache
Reserved-split runs need --split reserved --confirm-reserved and are logged permanently.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.corpus import load_corpus, validate_corpus
from clausetrace.harness import providers
from clausetrace.harness.runner import CACHE_DIR, run_eval

DEFAULT_MODELS = {"openai": "gpt-5.4-mini-2026-03-17", "anthropic": "claude-opus-5-5"}
DEFAULT_EFFORT = {"openai": "low", "anthropic": "medium"}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--provider", choices=["openai", "anthropic", "replay"], required=True)
    p.add_argument("--replay-of", choices=["openai", "anthropic"], help="Provider whose cached run to replay.")
    p.add_argument("--model")
    p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--split", choices=["dev", "reserved"], default="dev")
    p.add_argument("--confirm-reserved", action="store_true")
    p.add_argument("--cases", nargs="*", help="Specific case ids.")
    p.add_argument("--limit", type=int)
    p.add_argument("--max-usd", type=float, default=1.0, help="Hard cap on estimated spend for this run.")
    p.add_argument("--label", help="Short run label (defaults to model).")
    args = p.parse_args()

    if args.split == "reserved" and not args.confirm_reserved:
        raise SystemExit("Reserved split runs are logged permanently. Re-run with --confirm-reserved.")
    if not 0 < args.max_usd <= 5:
        raise SystemExit("--max-usd must be between 0 and 5.")

    manifest, cases, texts = load_corpus()
    errors = validate_corpus(manifest, cases, texts)
    if errors:
        raise SystemExit("Corpus invalid: " + "; ".join(errors[:5]))
    lock = json.loads((ROOT / "eval/termination/freeze.json").read_text())
    for name, expected in lock["files"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"{name} differs from the frozen corpus lock; version it before evaluating.")

    base = args.replay_of if args.provider == "replay" else args.provider
    if base is None:
        raise SystemExit("--provider replay needs --replay-of.")
    model = args.model or DEFAULT_MODELS[base]
    effort = args.effort or DEFAULT_EFFORT[base]
    live = {"openai": providers.OpenAIProvider, "anthropic": providers.AnthropicProvider}[base](model, effort)
    provider = (providers.ReplayProvider(CACHE_DIR, live.name, live.model, live.settings)
                if args.provider == "replay" else live)

    try:
        out, summary = run_eval(manifest, cases, texts, provider, split=args.split, case_ids=args.cases,
                                limit=args.limit, max_usd=args.max_usd, corpus_version=lock["version"],
                                label=args.label)
    except ValueError as exc:
        raise SystemExit(str(exc))
    m = summary["metrics"]
    print(f"\nRun {summary['run_id']}  ({summary['cases']}/{summary['planned_cases']} cases, "
          f"${summary['cost_usd']:.4f})")
    for name, ci in m.items():
        if ci["mean"] is not None:
            print(f"  {name:24} {ci['mean']:.3f}  [{ci['low']:.3f}, {ci['high']:.3f}]  n={ci['n']}")
    print(f"  outcomes: {summary['outcomes']}")
    print(f"Saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

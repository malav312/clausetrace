#!/usr/bin/env python3
"""Compare two eval runs: metric deltas and per-case flips on the cases both runs scored.

  compare_runs.py eval/runs/<A> eval/runs/<B>
"""
import json
from pathlib import Path
import sys


def load(run):
    run = Path(run)
    summary = json.loads((run / "summary.json").read_text())
    rows = {r["case_id"]: r for r in map(json.loads, (run / "scores.jsonl").read_text().splitlines())}
    return summary, rows


def main(a, b):
    sa, ra = load(a)
    sb, rb = load(b)
    print(f"A: {sa['run_id']}  {sa['model']}  ${sa['cost_usd']:.4f}")
    print(f"B: {sb['run_id']}  {sb['model']}  ${sb['cost_usd']:.4f}\n")
    print(f"{'metric':24} {'A':>18} {'B':>18} {'delta':>8}")
    empty = {"mean": None}
    for name in dict.fromkeys([*sa["metrics"], *sb["metrics"]]):
        x, y = sa["metrics"].get(name, empty), sb["metrics"].get(name, empty)
        fx = lambda c: "n/a" if c["mean"] is None else f"{c['mean']:.3f} [{c['low']:.2f},{c['high']:.2f}]"
        d = "" if None in (x["mean"], y["mean"]) else f"{y['mean'] - x['mean']:+.3f}"
        print(f"{name:24} {fx(x):>18} {fx(y):>18} {d:>8}")
    shared = sorted(set(ra) & set(rb))
    if len(shared) < max(len(ra), len(rb)):
        print(f"\nNote: only {len(shared)} cases are in both runs; flips cover those only.")
    flips = [(c, ra[c], rb[c]) for c in shared
             if ra[c]["answerability_exact"] != rb[c]["answerability_exact"] or ra[c]["evidence_hit"] != rb[c]["evidence_hit"]]
    print(f"\n{len(flips)} case(s) changed:")
    for cid, x, y in flips:
        print(f"  {cid:16} answerability {x['pred_answerability']} -> {y['pred_answerability']} "
              f"(gold {x['gold_answerability']}); evidence_hit {x['evidence_hit']} -> {y['evidence_hit']}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])

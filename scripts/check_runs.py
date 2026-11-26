#!/usr/bin/env python3
"""Check committed eval runs for integrity. Needs no API keys, network or CUAD download.

Fails if a run is missing files, scores unknown cases, carries unexpected (possibly text) fields,
has a summary that does not match its per-case scores, or has committed model outputs.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.harness import runs
from clausetrace.harness.runner import RUNS_DIR


def main():
    cases = json.loads((ROOT / "eval/termination/cases.json").read_text())["cases"]
    version = json.loads((ROOT / "eval/termination/freeze.json").read_text())["version"]
    problems = runs.check_runs(RUNS_DIR, cases, version)
    loaded = runs.load_runs(RUNS_DIR)
    if problems:
        print("\n".join(problems))
        raise SystemExit(f"{len(problems)} problem(s) in {len(loaded)} run(s).")
    current = runs.current_run_ids(loaded, version)
    print(f"{len(loaded)} run(s) OK; current comparison set: {', '.join(sorted(current)) or 'none'}")


if __name__ == "__main__":
    main()

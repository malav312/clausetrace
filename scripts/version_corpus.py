#!/usr/bin/env python3
"""Cut a new version of the termination corpus from the label-review log.

  version_corpus.py --check                                   # review statuses match the log (no CUAD needed)
  version_corpus.py --version termination-corpus-v2-draft --note "why"   # promote, validate, re-lock

Label and span edits are made to eval/termination/cases.json first (they mark earlier reviews
stale). This script then sets each case's review_status from eval/termination/adjudications.jsonl:
human_reviewed only where the latest decision is current and confirms the label, evidence span and
expected answer as they stand; everything else stays agent_reviewed_draft. It validates the corpus
against the CUAD download and rewrites the freeze lock. Older runs keep their recorded version.
"""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.harness import review

CASES = ROOT / "eval/termination/cases.json"
MANIFEST = ROOT / "data/curated/manifest.json"
LOCK = ROOT / "eval/termination/freeze.json"
DECISIONS = ROOT / "eval/termination/adjudications.jsonl"


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def mismatches(cases, statuses):
    return [f'{c["id"]}: review_status is {c["review_status"]}, adjudications support {statuses[c["id"]]}'
            for c in cases if c["review_status"] != statuses[c["id"]]]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true")
    p.add_argument("--version")
    p.add_argument("--note", help="What changed in this version (recorded in the lock).")
    args = p.parse_args()
    data = json.loads(CASES.read_text())
    statuses = review.review_statuses(data["cases"], review.latest_decisions(DECISIONS))
    if args.check:
        problems = mismatches(data["cases"], statuses)
        if problems:
            raise SystemExit("\n".join(problems + ["Run scripts/version_corpus.py --version ... to promote."]))
        print(f'{data["version"]}: review statuses match the log {dict(Counter(statuses.values()))}')
        return
    if not args.version or not args.note:
        raise SystemExit("--version and --note are required (or use --check).")
    lock = json.loads(LOCK.read_text())
    if args.version == lock["version"]:
        raise SystemExit(f"{args.version} is already locked; choose a new version name.")

    for case in data["cases"]:
        case["review_status"] = statuses[case["id"]]
    counts = Counter(statuses.values())
    data["version"] = args.version
    data["status"] = (f'{counts["human_reviewed"]} labels confirmed by one human reviewer; '
                      f'{counts["agent_reviewed_draft"]} remain agent-reviewed drafts. Not a legal accuracy benchmark.')
    manifest = json.loads(MANIFEST.read_text())
    manifest["version"] = args.version
    dump(CASES, data)
    dump(MANIFEST, manifest)

    from clausetrace.corpus import load_corpus, validate_corpus  # needs the CUAD download
    errors = validate_corpus(*load_corpus())
    if errors:
        raise SystemExit("\n".join(errors))
    files = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in (MANIFEST, CASES)}
    history = lock.get("history", [{"version": lock["version"], "note": lock["status"]}])
    history.append({"version": args.version, "date": date.today().isoformat(), "note": args.note,
                    "review_status": dict(counts)})
    dump(LOCK, {"version": args.version, "status": data["status"], "files": files, "history": history})
    print(f"Locked {args.version}: {dict(counts)}")


if __name__ == "__main__":
    main()

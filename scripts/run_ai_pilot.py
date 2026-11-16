#!/usr/bin/env python3
"""Plan or execute five development-only AI reviews. Never scores legal accuracy."""
import argparse
import hashlib
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.ai_review import capability, prepare_request, settings
from clausetrace.corpus import load_corpus, validate_corpus

FAMILIES = ("centrack", "dragon", "webhelp", "federated", "kubient")


def pilot_plan():
    manifest, cases, texts = load_corpus()
    errors = validate_corpus(manifest, cases, texts)
    if errors:
        raise ValueError("; ".join(errors))
    lock = json.loads((ROOT / "eval/termination/freeze.json").read_text())
    for name, expected in lock["files"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Frozen corpus changed; review its version before running the pilot.")
    config = settings()
    rows = []
    for fid in FAMILIES:
        family = next(f for f in manifest["families"] if f["id"] == fid)
        if family["split"] != "development":
            raise ValueError("Pilot family must be in the development partition.")
        docs = []
        for did in family["document_ids"]:
            source = next(d for d in manifest["documents"] if d["id"] == did)
            # One canonical block preserves every supplied character for offline sizing.
            docs.append({"id": did, "filename": source["title"], "role": source["role"],
                         "sha256": source["sha256"],
                         "blocks": [{"id": did + ":0", "text": texts[did]}]})
        _, metadata = prepare_request(docs, config)
        rows.append({"family_id": fid, "label": family["label"], "document_ids": family["document_ids"],
                     "draft_case_ids": [c["id"] for c in cases if c["family_id"] == fid],
                     "estimated_max_cost_usd_canonical_text": metadata["estimated_max_cost_usd"]})
    return {"mode": "plan_only", "model": config["model"], "families": rows,
            "configured_per_request_limit_usd": config["max_review_usd"],
            "maximum_five_request_budget_usd": round(5 * config["max_review_usd"], 4),
            "note": "Actual app requests include extraction locators and are budget-checked separately. No API calls made."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="Send these public development bundles to OpenAI through the running app.")
    args = parser.parse_args()
    plan = pilot_plan()
    if not args.execute:
        print(json.dumps(plan, indent=2))
        return
    if not capability()["enabled"]:
        raise SystemExit("Configure OPENAI_API_KEY locally before executing. No calls made.")
    _, cases, _ = load_corpus()
    output = ROOT / ".runtime" / ("ai-pilot-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json")
    results = {"mode": "live", "model": plan["model"], "legal_accuracy": None,
               "note": "Draft reference labels require human adjudication. No automated semantic correctness score.", "families": []}
    output.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url="http://127.0.0.1:8000/api", timeout=20) as client:
        def request(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        # Require all five existing development bundles before incurring any charge.
        available = request("GET", "/bundles")
        bundles = {}
        for row in plan["families"]:
            matches = [b for b in available if b["title"] == "[Corpus dev] " + row["label"]]
            if len(matches) != 1:
                raise SystemExit("Run scripts/import_corpus.py --all-development first; ambiguous/missing pilot bundle.")
            detail = request("GET", "/bundles/" + matches[0]["id"])
            expected = {did + ".html" for did in row["document_ids"]}
            if {d["filename"] for d in detail["documents"]} != expected or any(d["status"] != "ready" for d in detail["documents"]):
                raise SystemExit("Pilot bundle sources differ or are not ready.")
            # Bind the execution to local prepared source bytes, not titles alone.
            for doc in detail["documents"]:
                path = ROOT / "data/external/termination-v1" / doc["filename"]
                if hashlib.sha256(path.read_bytes()).hexdigest() != doc["sha256"]:
                    raise SystemExit("Pilot source hash mismatch.")
            bundles[row["family_id"]] = detail
        for row in plan["families"]:
            bid = bundles[row["family_id"]]["id"]
            job = request("POST", f"/bundles/{bid}/reviews", json={"mode": "model"})
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                job = request("GET", "/jobs/" + job["id"])
                if job["state"] in {"complete", "failed"}:
                    break
                time.sleep(1)
            detail = request("GET", f"/bundles/{bid}")
            results["families"].append({
                "family_id": row["family_id"], "job": job,
                "review": detail["review"] if job["state"] == "complete" and detail["review"] and detail["review"]["job_id"] == job["id"] else None,
                "attempt": next((a for a in detail["ai_attempts"] if a["job_id"] == job["id"]), None),
                "draft_reference_cases": [c for c in cases if c["id"] in row["draft_case_ids"]],
            })
            output.write_text(json.dumps(results, indent=2, default=str) + "\n")
            print(json.dumps({"family_id": row["family_id"], "state": job["state"], "report": str(output)}), flush=True)
            if job["state"] != "complete":
                raise SystemExit("Pilot stopped at first incomplete/failed job; no subsequent requests made.")


if __name__ == "__main__":
    main()

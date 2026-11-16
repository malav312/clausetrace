#!/usr/bin/env python3
"""Import prepared development families into the local app; never import eval labels."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all-development", action="store_true")
    group.add_argument("--family")
    args = parser.parse_args()
    subprocess.run([sys.executable, str(ROOT / "scripts/prepare_corpus.py")], check=True, stdout=subprocess.DEVNULL)
    manifest = json.loads((ROOT / "data/curated/manifest.json").read_text())
    families = [f for f in manifest["families"] if f["split"] == "development" and (args.all_development or f["id"] == args.family)]
    if not families:
        raise SystemExit("Choose a development family from data/curated/manifest.json.")
    directory = ROOT / "data/external/termination-v1"
    results = []
    with httpx.Client(base_url="http://127.0.0.1:8000/api", timeout=20) as client:
        def request(method, route, **kwargs):
            response = client.request(method, route, **kwargs)
            response.raise_for_status()
            return response.json()

        for family in families:
            title = "[Corpus dev] " + family["label"]
            bundles = request("GET", "/bundles")
            matches = [b for b in bundles if b["title"] == title]
            if len(matches) > 1:
                raise RuntimeError(f"Ambiguous existing bundles for {title}; inspect manually.")
            bundle = matches[0] if matches else request("POST", "/bundles", json={"title": title})
            bid = bundle["id"]
            files = {did: (directory / f"{did}.html").read_bytes() for did in family["document_ids"]}
            wanted = {hashlib.sha256(raw).hexdigest() for raw in files.values()}
            detail = request("GET", f"/bundles/{bid}")
            if any(d["sha256"] not in wanted for d in detail["documents"]):
                raise RuntimeError(f"Unexpected documents in {title}; refusing to mix corpora.")
            existing = {d["sha256"] for d in detail["documents"]}
            for did, raw in files.items():
                if hashlib.sha256(raw).hexdigest() in existing:
                    continue
                doc = next(d for d in manifest["documents"] if d["id"] == did)
                # App currently has two roles; a supplement is a modifying document.
                role = "agreement" if doc["role"] == "agreement" else "amendment"
                request("POST", f"/bundles/{bid}/documents", files={"file": (f"{did}.html", raw, "text/html")}, data={"role": role})
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                detail = request("GET", f"/bundles/{bid}")
                failed = [d for d in detail["documents"] if d["status"] == "failed"]
                if failed:
                    raise RuntimeError(f"Ingestion failed: {failed[0]['error']}")
                if all(d["status"] == "ready" for d in detail["documents"]):
                    break
                time.sleep(.5)
            else:
                raise RuntimeError(f"Ingestion timeout for {title}; restart importer after worker recovers.")
            if not detail["review"] or detail["review_stale"]:
                job = request("POST", f"/bundles/{bid}/reviews", json={"mode": "extractive"})
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    job = request("GET", f"/jobs/{job['id']}")
                    if job["state"] == "failed":
                        raise RuntimeError(f"Review failed: {job['error']}")
                    if job["state"] == "complete":
                        break
                    time.sleep(.5)
                else:
                    raise RuntimeError(f"Review timeout for {title}")
            result = {"family_id": family["id"], "bundle_id": bid, "document_count": len(files)}
            results.append(result)
            print(json.dumps(result), flush=True)
    (directory / "app-imports.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()

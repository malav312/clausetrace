#!/usr/bin/env python3
"""Validate and materialize the curated termination corpus from pinned CUAD data."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from clausetrace.corpus import load_corpus, validate_corpus, summary


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate sources, evidence, splits and frozen labels without writing.")
    args = parser.parse_args()
    manifest, cases, texts = load_corpus()
    errors = validate_corpus(manifest, cases, texts)
    lock = json.loads((ROOT / "eval/termination/freeze.json").read_text())
    for name, expected in lock["files"].items():
        actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        if actual != expected:
            errors.append(f"{name}: frozen corpus hash changed; review and version the corpus before updating its lock.")
    if errors:
        raise SystemExit("\n".join(errors))
    report = summary(manifest, cases)
    report["integrity"] = "passed"
    if args.check:
        print(json.dumps(report, indent=2))
        return
    directory = ROOT / "data/external/termination-v1"
    directory.mkdir(parents=True, exist_ok=True)
    for doc in manifest["documents"]:
        # IDs are authored repository metadata, but never allow filesystem traversal.
        did = doc["id"]
        if not did.startswith("cuad-") or not did[5:].isdigit():
            raise ValueError("Invalid document ID")
        (directory / f"{did}.txt").write_text(texts[did])
        title = html.escape(doc["title"])
        paragraphs = [p for p in texts[did].split("\n\n") if p.strip()]
        body = "".join("<p>" + html.escape(p) + "</p>" for p in paragraphs)
        (directory / f"{did}.html").write_text(
            '<!doctype html><html><head><meta charset="utf-8"><title>' + title + "</title></head><body><h1>" + title +
            "</h1><p>Source: The Atticus Project, CUAD v1, CC BY 4.0. "
            "Extracted-text derivative, not an original filing. Original page locations unverified.</p>" + body + "</body></html>")
    sections = []
    for split in ["development", "evaluation"]:
        split_cases = [c for c in cases if next(f for f in manifest["families"] if f["id"] == c["family_id"])["split"] == split]
        # Never include answers or gold evidence in model inputs.
        inputs = [{k: c[k] for k in ["id", "family_id", "document_ids", "question"]} for c in split_cases]
        labels = []
        for case in split_cases:
            label = dict(case)
            label["evidence"] = [
                {**ev, "quote": texts[ev["document_id"]][ev["start"]:ev["end"]]}
                for ev in case["evidence"]
            ]
            labels.append(label)
            esc = html.escape
            quotes = "".join(
                f'<details><summary>{esc(e["document_id"])} · characters {e["start"]}–{e["end"]}</summary><blockquote>{esc(e["quote"])}</blockquote></details>'
                for e in label["evidence"]
            )
            sources = " · ".join(f'<a href="{esc(d)}.txt">{esc(d)}</a>' for d in case["document_ids"])
            sections.append(
                f'<article><p class="meta">{esc(split)} · {esc(case["id"])} · {esc(case["answerability"])}</p>'
                f'<h2>{esc(case["question"])}</h2><p>{esc(case["expected_answer"])}</p>'
                f'<p><strong>Must not claim:</strong> {esc("; ".join(case["must_not_claim"]))}</p>'
                f'<p>Supplied documents: {sources}</p>{quotes}</article>')
        dump(directory / split / "inputs.json", inputs)
        dump(directory / split / "labels.json", labels)
    dump(directory / "summary.json", report)
    (directory / "review.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>ClauseTrace corpus review</title><style>body{max-width:960px;margin:40px auto;padding:0 24px;'
        'font:16px/1.6 system-ui;color:#183c30;background:#f7f7f0}article{background:white;padding:24px;'
        'margin:20px 0;border:1px solid #d5ded6;border-radius:12px}h2{font-size:20px}.meta{color:#58685e}'
        'blockquote{white-space:pre-wrap;font-size:14px}summary{cursor:pointer}a{color:#226349}</style>'
        '<h1>Termination corpus · review packet</h1><p>15 families · 18 documents · 64 draft questions. '
        'Agent-reviewed drafts pending independent human review. This is not a legal-accuracy benchmark.</p>'
        '<p>Source: <a href="https://www.atticusprojectai.org/cuad/">The Atticus Project, CUAD v1</a>, CC BY 4.0. '
        'Text and citations are dataset derivatives; original filings and page coordinates are not verified. '
        'The evaluation partition is reserved for future pipeline scoring, not a secret or contamination-free test.</p>'
        + "".join(sections) + "</html>")
    print(json.dumps({**report, "directory": str(directory), "review_packet": str(directory / "review.html")}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, FileNotFoundError) as exc:
        raise SystemExit(str(exc))

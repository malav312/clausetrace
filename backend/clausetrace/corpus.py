"""Reproducible CUAD subset and source-span integrity checks (not legal scoring)."""
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


# human_reviewed is set only by scripts/promote_labels.py from the adjudication log.
REVIEW_STATUSES = {"agent_reviewed_draft", "human_reviewed"}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_corpus(root: Path = ROOT):
    manifest = json.loads((root / "data/curated/manifest.json").read_text())
    cases = json.loads((root / "eval/termination/cases.json").read_text())["cases"]
    archive = root / "data/external/cuad/data.zip"
    if not archive.exists():
        raise ValueError("Run scripts/fetch_cuad.py first.")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest["source"]["archive_sha256"]:
        raise ValueError("CUAD archive hash changed; refusing to use stale offsets.")
    with zipfile.ZipFile(archive) as z:
        if z.getinfo("CUADv1.json").file_size > 150_000_000:
            raise ValueError("CUAD annotation size exceeds limit.")
        records = json.loads(z.read("CUADv1.json"))["data"]
    titles = {c["title"]: c for c in records}
    texts = {}
    for doc in manifest["documents"]:
        record = titles[doc["title"]]
        if len(record["paragraphs"]) != 1:
            raise ValueError("Expected one canonical CUAD context per document.")
        texts[doc["id"]] = record["paragraphs"][0]["context"]
    return manifest, cases, texts


def validate_corpus(manifest, cases, texts):
    errors = []
    documents = {d["id"]: d for d in manifest["documents"]}
    families = {f["id"]: f for f in manifest["families"]}
    for name, items in [("document", manifest["documents"]), ("family", manifest["families"]), ("case", cases)]:
        if len({x["id"] for x in items}) != len(items):
            errors.append(f"duplicate {name} id")
    ownership = {}
    for family in families.values():
        if family["split"] not in {"development", "evaluation"}:
            errors.append(f'{family["id"]}: invalid split')
        for doc_id in family["document_ids"]:
            if doc_id in ownership:
                errors.append(f"{doc_id}: document belongs to multiple families")
            ownership[doc_id] = family["id"]
            if doc_id not in documents:
                errors.append(f"{doc_id}: unknown family document")
        for relation in family.get("relations", []):
            if relation.get("type") not in {"amends", "supplements", "acknowledges_prior_amendment"}:
                errors.append(f'{family["id"]}: invalid relation type')
            if relation["from"] == relation["to"]:
                errors.append(f'{family["id"]}: self relation')
            if not relation.get("evidence"):
                errors.append(f'{family["id"]}: relation evidence required')
            if any(ev["document_id"] != relation["from"] for ev in relation.get("evidence", [])):
                errors.append(f'{family["id"]}: relation evidence must come from referencing document')
            if relation["from"] not in family["document_ids"] or relation["to"] not in family["document_ids"]:
                errors.append(f'{family["id"]}: relation outside family')
            for ev in relation.get("evidence", []):
                _validate_span(ev, family["document_ids"], texts, errors, family["id"])
    hashes = {}
    for doc_id, doc in documents.items():
        if doc_id not in ownership:
            errors.append(f"{doc_id}: orphan document")
        text = texts.get(doc_id)
        if text is None or sha(text) != doc["sha256"]:
            errors.append(f"{doc_id}: source hash mismatch")
        if text is not None and len(text) != doc["characters"]:
            errors.append(f"{doc_id}: character count mismatch")
        prior = hashes.get(doc["sha256"])
        if prior and ownership.get(prior) != ownership.get(doc_id):
            errors.append(f"{doc_id}: duplicate source in multiple families")
        hashes[doc["sha256"]] = doc_id
    for case in cases:
        cid = case["id"]
        family = families.get(case["family_id"])
        if not family or not case["document_ids"] or not set(case["document_ids"]) <= set(family["document_ids"]):
            errors.append(f"{cid}: documents outside case family")
        if case["answerability"] not in {"answerable", "ambiguous", "not_found", "needs_external_facts"}:
            errors.append(f"{cid}: invalid answerability")
        if case["review_status"] not in REVIEW_STATUSES:
            errors.append(f"{cid}: unsupported review status")
        if not case["question"].strip() or not case["expected_answer"].strip():
            errors.append(f"{cid}: missing question or answer")
        if case["answerability"] in {"answerable", "ambiguous"} and not case["evidence"]:
            errors.append(f"{cid}: evidence required")
        for ev in case["evidence"]:
            _validate_span(ev, case["document_ids"], texts, errors, cid)
    return errors


def _validate_span(ev, allowed, texts, errors, cid):
    text = texts.get(ev["document_id"])
    if ev["document_id"] not in allowed or text is None:
        errors.append(f"{cid}: evidence outside supplied documents")
        return
    a, b = ev["start"], ev["end"]
    if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(text):
        errors.append(f"{cid}: evidence out of bounds")
    elif sha(text[a:b]) != ev["sha256"]:
        errors.append(f"{cid}: evidence hash mismatch")


def summary(manifest, cases):
    return {
        "version": manifest["version"],
        "families": len(manifest["families"]),
        "documents": len(manifest["documents"]),
        "questions": len(cases),
        "family_splits": dict(Counter(f["split"] for f in manifest["families"])),
        "question_splits": dict(Counter(next(f["split"] for f in manifest["families"] if f["id"] == c["family_id"]) for c in cases)),
        "answerability": dict(Counter(c["answerability"] for c in cases)),
        "categories": dict(Counter(c["category"] for c in cases)),
        "review_status": dict(Counter(c["review_status"] for c in cases)),
        "review_note": "human_reviewed: one reviewer confirmed label, evidence span and expected answer "
                       "(eval/termination/adjudications.jsonl); not independent legal review.",
        "accuracy": "Not measured. Integrity checks are not legal accuracy evaluation.",
    }

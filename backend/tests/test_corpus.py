"""Corpus integrity tests need no database or downloaded contracts."""
from copy import deepcopy
import hashlib

import pytest
from clausetrace.corpus import validate_corpus


def fixture():
    text = "Either party may end on 30 days written notice."
    digest = hashlib.sha256(text.encode()).hexdigest()
    manifest = {
        "documents": [{"id": "d1", "title": "Contract", "sha256": digest, "characters": len(text)}],
        "families": [{"id": "f1", "split": "development", "document_ids": ["d1"], "relations": []}],
    }
    cases = [{"id": "q1", "family_id": "f1", "document_ids": ["d1"],
              "question": "How much notice?", "expected_answer": "30 days, in writing.",
              "answerability": "answerable", "review_status": "agent_reviewed_draft",
              "evidence": [{"document_id": "d1", "start": 0, "end": len(text), "sha256": digest}],
              "must_not_claim": ["Immediate termination"]}]
    return manifest, cases, {"d1": text}


def test_valid_spans_and_content():
    assert validate_corpus(*fixture()) == []


@pytest.mark.parametrize("mutation,expected", [
    ("changed_source", "source hash"),
    ("wrong_span_hash", "evidence hash"),
    ("out_of_bounds", "bounds"),
    ("cross_family", "family"),
    ("split_leakage", "multiple families"),
    ("duplicate_case", "duplicate case"),
    ("unsupported_answer", "evidence required"),
    ("unreviewed_promoted", "review status"),
])
def test_reject_corruption_and_leakage(mutation, expected):
    manifest, cases, texts = deepcopy(fixture())
    if mutation == "changed_source": texts["d1"] += "Changed."
    elif mutation == "wrong_span_hash": cases[0]["evidence"][0]["sha256"] = "0" * 64
    elif mutation == "out_of_bounds": cases[0]["evidence"][0]["end"] = 1000
    elif mutation == "cross_family": cases[0]["document_ids"] = ["not-in-family"]
    elif mutation == "split_leakage":
        manifest["families"].append({"id": "f2", "split": "evaluation", "document_ids": ["d1"], "relations": []})
    elif mutation == "duplicate_case": cases.append(deepcopy(cases[0]))
    elif mutation == "unsupported_answer": cases[0]["evidence"] = []
    elif mutation == "unreviewed_promoted": cases[0]["review_status"] = "human_verified"
    errors = validate_corpus(manifest, cases, texts)
    assert any(expected in e for e in errors), errors


@pytest.mark.parametrize("bad_relation", ["empty", "wrong_source", "unknown_type", "self"])
def test_relationships_require_source_evidence(bad_relation):
    m, c, texts = fixture()
    m["documents"].append({**m["documents"][0], "id": "d2"})
    texts["d2"] = texts["d1"]
    m["families"][0]["document_ids"].append("d2")
    relation = {"type": "amends", "from": "d2", "to": "d1",
                "evidence": [{**c[0]["evidence"][0], "document_id": "d2"}]}
    if bad_relation == "empty": relation["evidence"] = []
    if bad_relation == "wrong_source": relation["evidence"][0]["document_id"] = "d1"
    if bad_relation == "unknown_type": relation["type"] = "guessed_from_filename"
    if bad_relation == "self": relation["to"] = "d2"
    m["families"][0]["relations"] = [relation]
    assert any("relation" in error for error in validate_corpus(m, c, texts))


def test_real_corpus_integrity_when_downloaded():
    from clausetrace.corpus import ROOT, load_corpus
    if not (ROOT / "data/external/cuad/data.zip").exists():
        pytest.skip("Download CUAD to check source-backed corpus integrity.")
    m, c, texts = load_corpus()
    assert validate_corpus(m, c, texts) == []


def test_prepared_exports_keep_labels_out_of_inputs_and_html_clean():
    import json
    import subprocess
    import sys
    from clausetrace.corpus import ROOT, load_corpus
    from clausetrace.documents import extract_document
    if not (ROOT / "data/external/cuad/data.zip").exists():
        pytest.skip("Download CUAD to check generated corpus exports.")
    subprocess.run([sys.executable, str(ROOT / "scripts/prepare_corpus.py")], check=True, capture_output=True)
    manifest, cases, texts = load_corpus()
    directory = ROOT / "data/external/termination-v1"
    for doc in manifest["documents"]:
        file = directory / (doc["id"] + ".html")
        blocks = extract_document(file.read_bytes(), file.name)
        assert blocks[0]["text"] == doc["title"]
        assert sum(b["text"] == doc["title"] for b in blocks) == 1
    emitted = []
    expected = {c["id"]: c for c in cases}
    for split in ["development", "evaluation"]:
        inputs = json.loads((directory / split / "inputs.json").read_text())
        labels = json.loads((directory / split / "labels.json").read_text())
        for row in inputs:
            assert set(row) == {"id", "family_id", "document_ids", "question"}
            assert row["document_ids"] == expected[row["id"]]["document_ids"]
        assert {r["id"] for r in inputs} == {r["id"] for r in labels}
        for row in labels:
            for evidence in row["evidence"]:
                assert evidence["quote"] == texts[evidence["document_id"]][evidence["start"]:evidence["end"]]
        emitted.extend(r["id"] for r in inputs)
    assert len(emitted) == len(set(emitted)) == len(cases)

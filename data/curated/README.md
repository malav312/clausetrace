# Termination corpus v1

15 purposefully selected commercial service agreement families, containing 18 CUAD documents and 64 ClauseTrace questions. Includes hosting, outsourcing, research services, payment services, and one financial-services amendment family. This is a small mixed-industry development corpus, not a representative legal benchmark.

## Reproduce

From the project root:

```bash
.venv/bin/python scripts/fetch_cuad.py
.venv/bin/python scripts/prepare_corpus.py
.venv/bin/python scripts/prepare_corpus.py --check
```

With the local app running, import sources using `.venv/bin/python scripts/import_corpus.py --all-development` or `--family federated`. Repeated runs resume existing imports by title and content hash. Run only one importer at a time. The app labels supplemental documents as amendments because it currently has only agreement/amendment roles; the corpus manifest retains the more precise role.

Open `data/external/termination-v1/review.html` to inspect questions, draft answers and exact evidence. Canonical text, HTML derivatives and separate input/label files are generated locally. Downloaded contract text is not committed.

The source is [The Atticus Project's CUAD v1](https://www.atticusprojectai.org/cuad/), declared CC BY 4.0. The manifest pins the archive and each canonical text by SHA-256 and preserves each exact CUAD title, including its filing metadata. Original SEC exhibit URLs and PDF page coordinates have **not** been independently verified. Do not describe the HTML derivatives as original filings.

## Labels and splits

- 10 development families / 44 questions; 5 reserved evaluation families / 20 questions.
- Every selected document in a known agreement family stays in one split. The Federated base and both amendments remain together; Kubient's two dataset parts remain together.
- Labels were authored through agent inspection of source passages. They do not inherit the legal-review status of CUAD's original extraction annotations.
- All labels are `agent_reviewed_draft`. Independent human review and adjudication are outstanding.
- Cases distinguish answerable, ambiguous, not found in supplied text, and requiring external facts. Absence in supplied text is not proof that no legal right exists.
- Case `document_ids` defines what is supplied. Amendment-only cases deliberately withhold the base. Never add other family documents to those inputs.
- Each evidence span uses zero-based Unicode character offsets, end exclusive, in the unchanged CUAD context, with a SHA-256 for its exact text. These are not PDF page or byte offsets.
- Expected answers are paraphrases. `must_not_claim` records important errors a future evaluation should catch.
- No legal accuracy score is reported. Source/citation validation tests only integrity.
- The source is public, and this agent has inspected both partitions to author labels. Model pretraining contamination cannot be ruled out. The reserved split is for future pipeline development discipline, not a blind independent benchmark.
- The lock in `eval/termination/freeze.json` detects accidental changes to source selection and cases. Corrections require review, a new version, and refreshed hashes. Do not tune against evaluation answers.
- U.S. filing origin does not imply U.S. governing law. This corpus supports document-bound analysis, not jurisdiction-specific advice.

The Federated family includes a 2004 base agreement and amendments effective in 2009 and 2016, linked by explicit references in their text. The Kubient later exhibit identifies the February 2020 MSA and overrides specific Exhibit A payment terms. Those links do not establish that every historical amendment is present.

## Next data work

Obtain and verify original exhibits/PDFs, increase the number of amendment families, have a qualified reviewer correct and adjudicate the draft labels, and broaden the evaluation population before making performance claims.

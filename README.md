# ClauseTrace

An evidence-backed termination review workbench for commercial agreements. Inspect contract findings beside exact source passages, record reviewer decisions, and keep an auditable history.

**Current increment:** a working React/Python/PostgreSQL evidence and human-review foundation. The included Northstar scenario is a **curated synthetic reference**, not model output. Uploaded documents use a **keyword evidence baseline**, with all findings marked **Not assessed**. Live model generation/verification is the next milestone, not implemented or implied by this demo.

## Run locally

Requirements: Python 3.13, Node 22, PostgreSQL 18. The launch script is tested on macOS with PostgreSQL installed through Homebrew. It uses a dedicated cluster in `.runtime/postgres` and a Unix socket on port 55439; it does not change an existing database server.

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r backend/requirements.lock
cd frontend
npm ci
cd ..
./scripts/dev.sh
```

Open http://127.0.0.1:5173. API documentation is at http://127.0.0.1:8000/docs. Ctrl-C stops the app processes; the local database remains running. Stop that project database with `pg_ctl -D .runtime/postgres stop` when finished.

For an existing database, export `DATABASE_URL` before launching. A Docker Compose database configuration is supplied as an alternative; it was not exercised in this environment. Set `POSTGRES_PASSWORD`, run `docker compose up -d`, and use the matching connection URL on port 54329. Never expose this unauthenticated prototype to a network or upload confidential client material.

## What works

- Synthetic contract plus amendment with six individually cited reference findings.
- Local PDF/HTML uploads, immutable byte hashes, and isolated text extraction.
- PDF page/coordinate metadata and HTML passage locators. The interface displays extracted source text; original files can be downloaded. A PDF canvas with coordinate overlays is not yet implemented.
- Durable background ingestion and extraction jobs with retries, expiring leases, and fenced writes.
- Finding filters, source navigation, accept/flag/correct actions, persistent history, and JSON export.
- Server-side bundle scoping, exact-citation validator, file/page limits, visible extraction failures, and detection of stale reports.

## Data

The repository includes only authored synthetic contract fixtures. Download the official CUAD text/annotation release locally:

```bash
.venv/bin/python scripts/fetch_cuad.py
```

To import an inspected hosting example into the running app, run `.venv/bin/python scripts/import_cuad_example.py`. Its generated HTML explicitly identifies itself as a CUAD text derivative rather than an original filing.

The downloader saves the release, SHA-256 manifest, and 25 filename-selected candidates under ignored `data/external/cuad/`. Selection is provisional: company names can contain “services” even when the document is another contract type. Inspect each candidate before admitting it to a benchmark. The archive does not supply the complete page-location workflow; original PDF acquisition is a separate step.

Publisher: The Atticus Project. Dataset declaration: CC BY 4.0; retain attribution and inspect source terms before redistributing underlying contracts. Sources: [official dataset](https://huggingface.co/datasets/theatticusproject/cuad), [official repository](https://github.com/The-Atticus-Project/cuad), [dataset licensing](https://www.atticusprojectai.org/research/). No CUAD contract text is committed to this repository. SEC agreement/amendment collection is planned, not yet performed.

## Curated termination corpus

Phase 1 adds 15 agreement families, 18 source documents and 64 agent-reviewed draft questions: 44 development questions and 20 reserved evaluation questions. Related agreements and amendments stay in the same partition. These labels still require independent human review.

```bash
.venv/bin/python scripts/prepare_corpus.py
.venv/bin/python scripts/prepare_corpus.py --check
.venv/bin/python scripts/import_corpus.py --all-development
```

Download CUAD first using the command above. Preparation creates a local review packet at `data/external/termination-v1/review.html`, canonical texts, HTML derivatives, and separate model-input/answer-label files. The importer requires the local app and worker to be running, can resume partial imports, and keeps reserved evaluation families out of the app. It imports source documents only; review findings remain the keyword baseline.

See [corpus provenance and reproduction](data/curated/README.md). Original filing URLs and PDF coordinates are not yet independently verified.

## Tests and evaluation

Create a dedicated test database (do not point tests at production):

```bash
createdb -h /private/tmp -p 55439 clausetrace_test
./scripts/check.sh
```

Set `TEST_DATABASE_URL` for another dedicated test database. Tests exercise actual PostgreSQL persistence. They leave uniquely named test records in that database.

The evaluation in `eval/` is a 12-case synthetic development fixture. The keyword baseline gets 10/12 candidate-presence decisions right, missing an alternative phrasing and retrieving an irrelevant copyright notice. This is useful failure evidence, **not an 83% legal-accuracy claim**, a held-out benchmark, or a claim-support evaluation. Run `.venv/bin/python scripts/evaluate.py` to regenerate the report.

## Next milestones

1. Curate real service agreements, acquire original PDFs, and confirm agreement/amendment families.
2. Add typed model generation and a separate verifier, with exact-quote checks, explicit abstention, provider/prompt versions, and run budgets.
3. Compare keyword retrieval with PostgreSQL full-text plus pgvector; retain complexity only if measured results improve.
4. Build a frozen 50–75-question evaluation set with reviewed evidence labels and group-level train/test separation.
5. Add PDF coordinate highlighting, revision-aware amendment handling, and a fixed-sample hosted demo.
6. Validate time saved and willingness to pay with actual reviewers before building paid organization features.

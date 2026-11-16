# ClauseTrace initial workbench implementation plan

> **For agentic workers:** Use superpowers:executing-plans to implement task by task.

**Goal:** Deliver a runnable local evidence-review workflow with reproducible synthetic examples, actual document ingestion, durable review actions, and a tested foundation for model evaluation.

**Architecture:** React + TypeScript/Vite calls a Python FastAPI service. PostgreSQL holds bundles, documents, jobs, results, and append-only review events. A separate Python worker processes durable jobs. Originals are immutable files; extraction retains evidence locators.

**Tech Stack:** React, Vite, TypeScript, FastAPI, psycopg, PostgreSQL, PyMuPDF, BeautifulSoup, pytest.

**Spec:** ../specs/clausetrace-design.md (approved design, renamed and updated for user's frontend flexibility).

## Global constraints

Local single-user/public-data release. No cloud publishing. Never present synthetic/reference findings as model-generated analysis. Cross-bundle evidence is forbidden. Source text and reviewer corrections remain separate. Scanned PDFs fail explicitly. No arbitrary remote URL fetching through the UI. Ten files, 20 MB each, 500 PDF pages per bundle. No automated legal action.

## Review focus

- Wrong-document citations and tampered evidence IDs must be rejected (task 1/2).
- Malicious HTML renders as text and cannot run scripts (task 1/3).
- Partial ingestion cannot silently create a complete review (task 2).
- Duplicate jobs or expired worker leases cannot overwrite a newer run (task 2).
- Review edits and filters survive reload and cannot alter machine findings (task 2/3).

## Task 1: Evidence foundation

Files: backend/clausetrace/documents.py, models.py; backend/tests/test_documents.py; data/synthetic/; scripts/fetch_cuad.py.
Interface: extract_document(bytes, filename) -> list[Block] with text, locator, page, bbox; validate_citations(findings, blocks) rejects absent IDs or mismatching quotes.
- [x] Write tests for sanitized HTML, PDF coordinates, empty/scanned PDFs, unsupported formats, exact quote and bundle isolation.
- [x] Observe tests fail for absent behavior.
- [x] Implement extraction with bounded subprocess parsing, immutable originals, typed findings, provenance manifests, and labeled synthetic fixtures.
- [x] Run pytest tests/test_documents.py; expect all pass.

## Task 2: Durable review API and worker

Files: backend/clausetrace/db.py, api.py, worker.py, review.py, seed.py; backend/tests/test_api.py; db/schema.sql.
Interfaces: GET /api/bundles; GET /api/bundles/{id}; POST /api/bundles; POST /api/bundles/{id}/documents; POST /api/bundles/{id}/reviews; GET /api/jobs/{id}; POST /api/bundles/{id}/findings/{finding_id}/events; GET /api/bundles/{id}/export.
- [x] Write API tests for ingest/review/reload, immutable corrections, invalid IDs, job idempotency, failed uploads, and explicit non-AI baseline status.
- [x] Observe failures, implement transaction-safe PostgreSQL persistence and worker leasing.
- [x] Provide a curated annotated demo and an extractive baseline for new files. Ruling: live model pipeline deferred to the next milestone; no provider or benchmark selected. Keep classifications honest.
- [x] Run full backend suite against an isolated local PostgreSQL database.

## Task 3: Review interface

Files: frontend/src/App.tsx, api.ts, types.ts, components/*, styles.css; frontend/src/*.test.tsx.
Interface: typed API client consumes task 2 routes; evidence source selection navigates to the cited block.
- [x] Write behavior tests for filtering, citation selection, and review actions; observe fail.
- [x] Build responsive workspace, finding cards, evidence panel, document upload, status polling, persisted decisions, JSON export, glossary and architecture notes.
- [x] Run frontend tests, TypeScript check, and production build.
- [x] Browser-check source navigation, flags/corrections, upload, empty/error states, and narrow layout.

## Task 4: Delivery and evaluation

Files: README.md, docs/decisions.md, docs/legal-glossary.md, eval/*, scripts/dev.sh, scripts/check.sh, compose.yaml.
- [x] Add reproducible regression evaluation of synthetic cases without calling it a legal accuracy benchmark.
- [x] Acquire official CUAD release into ignored data and produce source/hash manifest; inspect representative source, avoid unsupported redistribution claims.
- [x] Document commands, dependencies, completed scope, roadmap, and limitations.
- [x] Run full checks, obtain one independent code review, address important defects, and record results.

## Deliberate staging

This first executable increment implements milestones 1 and 2 and the demo mechanics for milestone 3. Production S3, pgvector/hybrid ranking, a 50–75-question qualified benchmark, verified SEC amendment bundles, and full amendment reasoning remain explicit subsequent milestones. No fabricated performance results.

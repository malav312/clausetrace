# ClauseTrace

An evidence-backed termination review workbench for commercial agreements, and the evaluation harness that measures how well language models answer termination questions from contract text.

![Termination review: findings beside the cited source passages](docs/screenshots/review.webp)

## What this project demonstrates

- **A question-level eval harness.** 64 termination questions over 18 public contracts (CUAD), split 44 / 20 into development and held-out sets by contract family. Deterministic scorers cover answer type, abstention and overclaiming, citation integrity and evidence overlap, with bootstrap 95% intervals. Runs are versioned, text-free in git, replayable for free from a response cache, and checked in CI.
- **Human review of the labels.** A local review page shows each question beside the contract with the gold evidence highlighted. A reviewer confirmed all 64 labels, the held-out ones blind before seeing any model answer. Review found 22 of 64 gold evidence spans too broad. Fixing them roughly doubled measured evidence recall (0.23–0.28 → 0.42–0.60) with no change to any model: the "weak models" were partly weak labels.
- **An LLM judge calibrated against those human grades.** It grades answer correctness and forbidden claims. It was tuned in-sample (92% agreement, κ 0.42) and then frozen. On held-out answers it agreed with the human on 37 of 38. It also caught grading slips the reviewer then corrected.
- **A held-out result, run once.** On 20 unseen questions, Claude Haiku and Claude Sonnet answered every question they attempted correctly in substance. Haiku was no worse at about 1/20 of the cost. Total model spend for the whole project was about $4.

![Evaluations view: three models compared with 95% intervals](docs/screenshots/evaluations.webp)

Details, tables and limits are in [Results](#results-2026-11-29). The corpus is small and was chosen deliberately rather than at random; one reviewer checked the labels, with no independent legal review; and the held-out questions turned out too easy to separate the models.

## The app

**Current increment:** local evidence review plus optional structured AI termination drafts. The Northstar scenario is a curated synthetic reference. Uploaded documents can use the keyword baseline or an explicitly requested AI review. Exact quotations are validated against supplied passages; semantic support and legal correctness remain unverified.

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

Phase 1 adds 15 agreement families, 18 source documents and 64 questions: 44 development questions and 20 reserved evaluation questions. Related agreements and amendments stay in the same partition. The current version is `termination-corpus-v5-draft`: 61 of 64 labels are confirmed by one human reviewer (label, evidence span and expected answer), including all 44 development questions and 17 of 20 reserved ones reviewed blind. The other 3 are reserved spans narrowed after review and awaiting confirmation. No label has independent legal review.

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

## Eval harness (question-level)

`backend/clausetrace/harness/` evaluates models against the frozen termination corpus one question at a time: each case supplies only its own documents and question, and the model returns an answerability class, a short answer and exact-quote citations. Gold labels never enter the prompt.

```bash
# Small, capped smoke run (needs ANTHROPIC_API_KEY in .env and the CUAD download)
.venv/bin/python scripts/run_eval.py --provider anthropic --model claude-haiku-5-5 --limit 3 --max-usd 0.10
# Full development split
.venv/bin/python scripts/run_eval.py --provider anthropic --model claude-opus-5-5 --max-usd 3
# Re-score a recorded run for free from the local response cache
.venv/bin/python scripts/run_eval.py --provider replay --replay-of anthropic --model claude-opus-5-5
# Diff two runs
.venv/bin/python scripts/compare_runs.py eval/runs/<A> eval/runs/<B>
```

Each run writes `eval/runs/<id>/` with `config.json` (provider, model, effort, prompt and scorer versions, case ids), `scores.jsonl` (per-case numbers, no contract text) and `summary.json` (bootstrap 95% CIs). `outputs.jsonl` quotes contract text and is git-ignored. Responses are cached under `.runtime/eval-cache/` so runs can be replayed.

Deterministic scorers: answerability accuracy and confusion matrix; abstention outcomes (attempted, false abstain, overclaim, correct abstain); citation integrity (quote found in the source, tolerating whitespace-only differences left by text extraction) beside the strict character-for-character exact rate; and character overlap between cited quotes and gold evidence spans (recall, precision, hit rate). Answer correctness against `expected_answer` and `must_not_claim` violations are graded by an LLM judge (below), which is only trusted as far as it agrees with human grades. Semantic support of each citation is not yet scored.

Safeguards: one attempt per request with no automatic retries; a preflight cost bound per request and a hard `--max-usd` cap per run; no refusal fallback to a different model, so refusals count against the model under test; the corpus freeze lock is checked before every run; reserved-split runs require `--confirm-reserved` and are appended to `eval/reserved-runs.jsonl`. Labels are agent-reviewed drafts, so scores describe agreement with those drafts, not legal accuracy.

### Results (2026-11-29)

Prompt `termination-qa-v2`, effort low, scorer `deterministic-v2`, corpus `termination-corpus-v5-draft`. Labels were confirmed by one human reviewer, not by independent legal review. Ranges are bootstrap 95% intervals; n is small, so differences inside the ranges are not established.

**Development split (44 questions; the prompt and judge were tuned on it):**

| Model | Answerability | Overclaims (of 7) | Evidence recall | Precision | Human: correct / partial / incorrect | Cost |
|---|---|---|---|---|---|---|
| Haiku | 0.89 [0.77, 0.98] | 2 | 0.49 [0.40, 0.61] | 0.92 | 39 / 3 / 2 | $0.05 |
| Sonnet | 0.98 [0.93, 1.00] | 1 | 0.51 [0.41, 0.61] | 0.95 | 43 / 0 / 0 | $0.84 |
| Opus | 0.98 [0.93, 1.00] | 1 | 0.60 [0.50, 0.70] | 0.92 | 42 / 1 / 0 | $1.75 |

**Reserved split (20 questions, held out; run once, labels reviewed blind before answers were shown):**

| Model | Answerability | Overclaims (of 4) | False abstains | Evidence recall | Precision | Human: correct | Cost |
|---|---|---|---|---|---|---|---|
| Haiku | 0.95 [0.85, 1.00] | 0 | 0 | 0.42 [0.30, 0.56] | 0.92 | 19 / 19 | $0.02 |
| Sonnet | 0.90 [0.75, 1.00] | 0 | 2 | 0.46 [0.33, 0.62] | 0.96 | 19 / 19 | $0.31 |

Every model answered every reserved question it attempted correctly in substance (one question's answers were not graded). Sonnet's two misses were declining to answer questions the documents do settle. On this corpus the cheapest model is not measurably worse on held-out questions. Every model quotes the key sentence but rarely the whole gold passage (recall about 0.4–0.6, precision above 0.9).

**What the review changed.** On the original agent-drafted labels, evidence recall was 0.23–0.28. Human review confirmed every answerability label and expected answer, but found 22 of 64 gold spans too broad. Narrowing them roughly doubled recall without any model change. Human review also overturned two "correct" grades and two `must_not_claim` ticks that the LLM judge had flagged.

**LLM judge.** Frozen `answer-judge-v3` (Haiku, about $0.01 per 40 answers). Tuned on the development grades: 92% agreement, kappa 0.42, 5 of 6 human non-correct answers caught, 7 of 124 false alarms. Out of sample on the reserved answers: 37 of 38 agree, 1 false alarm. The reserved split had no human non-correct answers, so its ability to catch errors out of sample is untested.

**Limits.** 15 agreement families from CUAD, chosen purposefully and not representative. One reviewer and no independent legal review. Development and reserved splits share a contract genre and the prompt was written by the same team. Reserved runs (and their free re-scores) are logged in `eval/reserved-runs.jsonl`.

### Evaluations view and CI

The app's **Evaluations** tab (`GET /api/evals`) reads the committed run files. It shows the latest complete development run per model for the current prompt and scorer, each metric with its 95% interval, a per-question grid of which models matched the label, and every run's history. It needs no API key or CUAD download.

`scripts/check_runs.py` checks committed runs: required files present, cases known, no unexpected (possibly text) fields in scores, summaries that recompute from their scores, and no committed `outputs.jsonl`. GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests against a Postgres 18 service, this run check, a keyword-baseline drift check, and the frontend tests and build. CI never calls a model and holds no API keys; re-scoring from the response cache stays local because cached responses quote contract text.

### LLM judge

```bash
.venv/bin/python scripts/run_judge.py --model claude-haiku-5-5 --limit 5 --max-usd 0.05   # smoke test
.venv/bin/python scripts/run_judge.py --model claude-haiku-5-5 --max-usd 0.20
.venv/bin/python scripts/run_judge.py --replay --model claude-haiku-5-5                    # free, from cache
```

`backend/clausetrace/harness/judge.py` grades each answer of the current comparison runs as correct, partial or incorrect, and lists the `must_not_claim` items it asserts. The judge sees the question, the label (answerability, expected answer, `must_not_claim`, gold evidence text) and the answer, but not which model wrote it or the full contract. Each run writes `eval/judge/<id>/` with `config.json`, `grades.jsonl` and `summary.json` (ids and verdicts only). The judge's rationales can quote contract text, so they go to the git-ignored `outputs.jsonl`. The summary compares the judge with the human grades from label review: agreement, Cohen's kappa, the human non-correct answers the judge also flags, judge false alarms on human-correct answers, and `must_not_claim` tick overlap, with the list of disagreements.

**Status (2026-11-25): not yet validated.** The human grades contain 126 correct and 4 partial answers, too few non-correct examples to measure a judge. The `answer-judge-v1` prompt on Haiku agreed on 86% (kappa 0.11), flagging 15 human-correct answers. Most flags penalised a different answerability class (already scored separately) or omitted "also review" pointers. `answer-judge-v2` fixes both, but those fixes were tuned on the same grades, so its 93% agreement (kappa ≈ 0, 0/4 partials caught) is in-sample. A Sonnet sample on the contested cases agreed with the Haiku judge, not with the human partials. Judge and human differ mainly on whether true but off-question content makes an answer partial. Several disagreements were grading slips the judge caught; the reviewer corrected them (hubei-02 and kubient-06 now incorrect, federated-03 ticks removed). Against the corrected grades (124 correct, 4 partial, 2 incorrect), Haiku v2 agrees on 95% (kappa 0.34), catches 2 of 6 non-correct answers and flags 3 of 124 correct ones. The remaining gap was mostly rubric: the reviewer marks true but off-question content as partial (dragon-03). `answer-judge-v3` adds that rule and agrees on 92% (kappa 0.42), catching 5 of 6 non-correct answers with 7 false alarms in 124, still in-sample. **v3 is frozen**: it is not tuned further, and its out-of-sample test is the reserved split (`run_judge.py --split reserved`) after those answers are graded by hand. About $0.13 spent on judging in total.

### Label review

```bash
.venv/bin/python scripts/review_labels.py            # http://127.0.0.1:8765
.venv/bin/python scripts/review_labels.py --split reserved
```

A local page for human adjudication of the draft labels. Each question shows its label, expected answer and `must_not_claim` items, with gold evidence washed in the contract text and each model's cited spans ruled beneath it. Cases where models disagree with the label come first, then cases where every model cites under 15% of the gold span. For each case you confirm or change the answerability class, judge the evidence span and expected answer, and optionally grade each model answer (correct / partial / incorrect, plus any `must_not_claim` violations). These grades are the human reference for calibrating a future LLM judge.

Decisions are appended to `eval/termination/adjudications.jsonl` (latest per case wins). They hold ids, verdicts and your note, never contract text, and carry a hash of the label content (question, documents, answerability, expected answer, evidence spans, `must_not_claim`) so later label edits mark the review stale. Model answers come from the newest local run per model for the current prompt version (their `outputs.jsonl` must exist). The reserved split is reviewed blind: a case's model answers, and any ordering derived from them, stay hidden until its label decision is saved. The page then reveals them for grading. The server binds to 127.0.0.1 and accepts writes only from its own page.

### Corpus versions

Label and span edits go into `eval/termination/cases.json`, which marks the affected reviews stale. Then cut a new version:

```bash
.venv/bin/python scripts/version_corpus.py --version termination-corpus-v3-draft --note "what changed"
.venv/bin/python scripts/version_corpus.py --check   # also run in CI
```

This sets each case's `review_status` from the review log: `human_reviewed` only where the latest decision is current and confirms the label, evidence span and expected answer as they stand. It then validates the corpus against the CUAD download and rewrites the freeze lock, which keeps a version history. Earlier runs keep their recorded corpus version and are not re-checked against newer labels. Re-score the current model runs for free with `run_eval.py --provider replay` (pass the recorded `--effort`, otherwise the replay refuses on a cache miss). The Evaluations tab compares runs on the current corpus version.

**v2 (2026-11-25):** review of all 44 development questions confirmed every answerability label and expected answer. It marked 19 gold evidence spans as too broad. These were narrowed to the sentences that carry each answer (median about 1,840 → 340 characters); the narrowed spans are drafts awaiting the reviewer's confirmation. Re-scored from the response cache, evidence recall roughly doubled (Haiku 0.23 → 0.49, Sonnet 0.23 → 0.49, Opus 0.28 → 0.57) while precision fell slightly (0.89–0.94). Answerability results are unchanged. Much of the earlier "low recall" was therefore over-broad labels rather than models missing evidence.

**v3 (2026-11-25):** a second pass confirmed 37 of the 44 development cases in full. The reviewer extended three narrowed spans by one sentence and flagged four others; those seven are revised drafts awaiting confirmation. Re-scored for free: evidence recall Haiku 0.49, Sonnet 0.51, Opus 0.60; precision 0.92–0.95; answerability unchanged.

## AI review (Phase 2)

Set `OPENAI_API_KEY` in the ignored project `.env` file (see `.env.example`). Keep the key server-side; do not use a `VITE_` variable or paste it into the app. Environment variables override file values. Then select a development bundle, click **Refresh AI configuration**, and **Run AI review**. This sends the supplied document text to OpenAI. The keyword workflow continues to work without a key.

The pinned model is `gpt-5.4-mini-2026-03-17`. Each draft covers eight termination categories with structured details, explicit missing-information states, and exact citations. Draft conclusions remain unverified even when quotations match. The API rejects oversized bundles rather than truncating documents. A run records source hashes, prompt/model versions, elapsed time, usage, and estimated cost. Failed or uncertain paid requests are never automatically replayed; retrying manually creates a new potentially billable request.

`CLAUSETRACE_MAX_REVIEW_USD` defaults to `0.25` and limits a conservative preflight estimate, not an invoice guarantee. Token-based estimates use the recorded price date; unknown usage is shown as unknown. There is no account-wide spending cap. Provider requests use `store: false`; this is not a promise of zero provider retention.

Plan the five-family development pilot without making model calls:

```bash
.venv/bin/python scripts/run_ai_pilot.py
```

After configuring the key and starting the app, execute it explicitly:

```bash
.venv/bin/python scripts/run_ai_pilot.py --execute
```

The pilot checks imported source hashes, uses only development families, and stops on its first failed/incomplete job. Reports are saved under ignored `.runtime/ai-pilot-*.json`. Reference labels are included for subsequent manual inspection, never in model prompts. The committed `eval/pilot-plan.json` is an offline plan, not a live result. Live model behavior and legal quality still require validation with a configured key and human review.

## Future work

1. **A harder question set.** The held-out questions did not separate the models, and no held-out answer was wrong, so the judge's error-catching was not tested out of sample. Target amendments that override earlier clauses, cross-references across documents, deadline arithmetic, and near-miss wording.
2. **Put the result into the product.** The app's AI review still uses a different, unevaluated model and prompt. Evaluate that pipeline with the harness, then consider the cheaper evaluated configuration.
3. **Independent legal review** of the labels, and a second reviewer to measure inter-annotator agreement.
4. **Claim-support verification** for each citation, original PDFs with coordinate highlighting, and revision-aware amendment handling.

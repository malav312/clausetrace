# ClauseTrace termination review design

Approved direction; implementation staging recorded in plan • November 15, 2026

ClauseTrace helps a reviewer establish what supplied commercial service agreements and their amendments say about termination. It returns structured findings linked to exact evidence, exposes uncertainty, and records human corrections. 

The user has selected this workflow and English-language agreements sourced from U.S. filings. Technology and implementation choices below are proposals, not previously approved requirements.

## Product and commercial hypothesis

The initial user is an in-house legal reviewer assessing a supplier or customer service agreement. The job is to answer who can terminate, on what grounds, with which notice and cure requirements, and with what continuing obligations or fees.

The commercial hypothesis is that reducing evidence gathering and cross-document comparison saves review time. Validate it with a small number of consenting reviewers using public or synthetic agreements. Measure time to a corrected review against manual review, count corrections, and ask where this fits into an existing workflow. Do not claim willingness to pay or lawyer-validated accuracy without evidence.

The open-source deliverable includes code, synthetic fixtures, evaluation tooling, source manifests, architecture decisions, and honest benchmark results. Potential paid value is managed hosting, organization controls, shared reviews, and integrations. Revenue and pricing remain hypotheses; neither billing nor enterprise integrations belongs in version one.

## Scope and boundaries

Support text-based PDFs and SEC HTML documents. The pilot focuses on service agreements; broader CUAD examples may test extraction but must be reported separately. Support one agreement and explicitly linked amendments per review. Start with a local single-user application using public data. A later public demo uses a fixed sample collection, with no arbitrary uploads or persistent visitor data.

The product reports what the supplied documents establish. It does not determine enforceability, research case law, decide whether a breach actually occurred, or send termination notices. U.S. filing provenance does not imply U.S. governing law. Record governing-law language when found and display it as context, without a jurisdiction-specific legal opinion.

Scanned PDFs are detected and marked unsupported in the first version; never silently process empty extraction. OCR, DOCX, deadline calendars, automated redlining, multi-agent orchestration, and multi-tenant deployment are deferred.

Failure includes presenting unsupported statements as established, citing the wrong document version, treating non-renewal as early termination, or reporting a missing passage as proof that no right exists.

## User workflow

1. Select a sample bundle or upload public files in the local application. Assign each file its role and confirm amendment links; suggested links require human confirmation.
2. Track ingestion status and see extraction warnings. Failed documents block a complete-bundle review; the user can explicitly proceed with an incomplete bundle that remains visibly marked.
3. Select the party perspective and review date. If a party cannot be resolved, show party-specific findings without guessing. A review date helps interpret explicitly dated amendments; filing dates are not effective dates.
4. Run a fixed termination review. Interactive free-form questions are deferred until after the initial evaluation; version one uses the structured report and evidence inspection only.
5. Read findings alongside original evidence. Clicking a citation opens the exact PDF location or HTML passage.
6. Accept, correct, or flag a finding. Preserve the AI result, reviewer changes, and supporting evidence separately.

The report covers termination for convenience, termination for cause, notice, cure, renewal and non-renewal, termination fees, survival, and amendment effects. Each category may contain multiple conditional findings rather than a single flattened answer.

## Legal concepts translated into behavior

These are working explanations for document review; interpretation depends on the specific language.

| Concept | Meaning | Required product behavior |
| --- | --- | --- |
| Termination for convenience | A contractual right to end without establishing breach, subject to conditions | Preserve the entitled party, timing, notice, and exceptions |
| Termination for cause | Ending for a specified trigger, such as a qualifying breach | Quote the trigger; do not infer that it occurred |
| Cure period | Time to remedy a breach before a specified consequence | Separate from advance termination notice; retain its start event |
| Non-renewal | Preventing continuation into a subsequent term | Never equate it with ending the current term early |
| Amendment | An agreed change to an existing agreement | Preserve changed section, scope, and effective date; never apply “latest file wins” |
| Survival | Obligations that continue after termination | Report continuing obligations separately |
| Notice mechanics | Rules for delivering effective notice | Capture delivery method and receipt conditions when relevant; do not calculate a definitive deadline from days alone |

Example fixture: the base agreement permits non-renewal with 60 days' notice. A claim that either party can terminate at any time with 60 days' notice is insufficiently supported unless another passage grants that right. An amendment changing a billing address must not change the termination finding.

## Approaches considered

The selected product direction is focused termination review. General legal Q&A makes completeness difficult to measure. Obligation tracking adds recurring operational workflows before evidence accuracy is established.

For implementation, three options remain credible:

| Approach | Benefit | Cost |
| --- | --- | --- |
| React and Python API plus worker — proposed | Uses existing interface experience and keeps parsing, retrieval, and evaluation in one backend language | Demonstrates less .NET work |
| React, .NET API, Python worker | Fits the full professional stack and separates application and AI services | Adds cross-language contracts, deployment, and debugging |
| TypeScript throughout | Fewer languages and shared frontend/backend types | Requires reassessing document and evaluation tooling around that choice |

Recommend the first option for the initial product. Revisit a .NET boundary if a real integration or service ownership need emerges. The user authorized the proposed backend and a simpler frontend; React with Vite is selected for this increment.

## Proposed architecture decisions

### One backend codebase with two processes

Use an React TypeScript interface, a Python FastAPI HTTP API, and a worker from the same Python package. The API validates requests and persists jobs; the worker performs ingestion and model calls. Keep modules for documents, retrieval, review, and evaluation. Two processes prevent long-running work from blocking HTTP requests without introducing independently deployed business microservices.

### PostgreSQL for structured data and initial job queue

Use PostgreSQL for document metadata, review runs, findings, review events, and jobs. Add pgvector for semantic retrieval. This keeps transactional data and retrieval filters together. A dedicated vector database adds another operational dependency without an established scale requirement.

Persist jobs transactionally with the operation that schedules them. Workers lease jobs, heartbeat, retry transient failures with bounded backoff, and expose terminal failure. Use unique idempotency keys for processing stages; assume at-least-once execution. Record model attempts separately because a timeout can leave uncertain provider billing. Queue state must survive worker restarts. Revisit SQS when deployment and workload justify a separate queue; document that migration rather than implementing both now.

### Originals remain immutable and independently identifiable

Store originals behind a filesystem storage adapter locally; support an S3 adapter when deploying. Hash original bytes, retain the source URL, download date, source version, attribution, and parser version. Do not overwrite an original when extraction changes.

Store PDF text blocks with page index and bounding boxes, and HTML blocks with stable anchors into a stored sanitized snapshot. Keep source locators distinct from retrieval chunks. A chunk can span several blocks; a citation references the smallest adequate evidence spans. HTML citations use sections, not invented PDF page numbers.

### Retrieve only within the selected bundle

Combine PostgreSQL text search and vector similarity, merging ranked candidates. Keyword matching helps with section numbers and defined terms; semantic matching helps with varied phrasing. Include adjacent context, referenced sections, and explicitly linked amendments. Compare this against keyword-only retrieval before claiming the extra complexity improves results.

Scope every document query by bundle ID on the server. Never search unrelated public contracts to fill a missing contractual right. The public corpus supplies sample reviews and evaluation cases; it is not authority governing a user's agreement.

### Structured claims with explicit evidence

Generate typed findings containing category, party, trigger, condition, normalized value where appropriate, source spans, and uncertainty. Validate schemas and confirm quoted text against stored extraction. Reject fabricated evidence IDs. A correct quote establishes citation integrity, not that it supports the claim.

Run a separate verification pass over each claim and its evidence, retrieving possible counterevidence within the bundle. Classify evidence as supported, contradicted, or insufficient. Keep processing errors and “not assessed” separate from these labels. A separate model invocation is not an independent legal authority; correlated failures remain possible.

Persist conflicting support and contradiction instead of reducing everything to a green badge. Check amendment scope and effective language before marking a provision superseded. When document order or applicability is uncertain, expose both passages and require review.

### Model choice follows a measured comparison

Use a provider adapter and versioned structured prompts. Select the initial provider and model during implementation after verifying current structured-output support, price, data handling, and performance on development fixtures. Credentials stay server-side. Tests use deterministic stubs; live runs require user-provided credentials and an explicit run budget. Do not claim stub output is AI analysis.

Track token usage, estimated cost, latency, retries, model identifier, and prompt version. Cap per-run calls and provide cancellation between stages. Tune on development examples only. Fine-tuning is deferred until measured failures justify it.

### Human review is append-only

Review actions create events with actor, timestamp, original finding, correction, and reason. Corrections never silently replace model output. This supports measuring disagreement and reconstructing a review. In local mode the actor is an explicitly labeled local reviewer identity, not an authenticated enterprise identity.

### Public prototype security has explicit limits

Validate file type and size, isolate parser execution with resource limits, sanitize HTML, and escape document text in the interface. Treat document instructions as untrusted data. Model calls have no action tools. Uploaded content cannot authorize requests to external URLs. Bind local services to loopback. Proposed initial limits are ten files per bundle, 20 MB per file, and 500 extracted pages per bundle; benchmark and adjust deliberately.

A public fixed-sample demo requires throttling and spend controls before activation. Private uploads, organization authentication, tenant isolation, retention controls, and provider data agreements are a separate deployment milestone.

## Data acquisition and evaluation

Start with CUAD's official release, selecting relevant contracts after inspection. Target 20–30 development contracts and 5–10 verified SEC agreement/amendment bundles, adjusting if suitable service agreements are scarce. Keep other contract types out of the primary product metric. Download selected SEC exhibits using published discovery interfaces, identifying the client, caching requests, and using a conservative rate below the published maximum.

Keep a manifest of source URLs, release identifiers, hashes, source terms, attribution, contract type, redactions, and bundle relationships. Public filing availability does not guarantee a complete contract history. Missing schedules or redactions must remain visible. Review redistribution terms before bundling third-party originals in the repository; use source manifests and reproducible downloads by default.

Sources verified in this conversation:

- [Official CUAD dataset](https://huggingface.co/datasets/theatticusproject/cuad): PDFs, text, and clause annotations.
- [Atticus research and dataset licensing](https://www.atticusprojectai.org/research/): published CC BY 4.0 dataset terms.
- [SEC automated access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data): discovery, client identification, and rate limits.

Create 50–75 initial review questions with expected evidence, acceptable findings, prohibited inferences, and reviewer status. Include partial support, wrong party, wrong notice period, non-renewal confusion, unrelated amendments, contradictory clauses, absent evidence, and parser failures. Synthetic fixtures are labeled separately from real contracts. Human-authored labels are provisional until reviewed by someone qualified; model suggestions do not become gold labels automatically.

Split by agreement family and near-duplicate group, keeping all amendments together. Freeze a held-out set before prompt tuning. Existing public datasets may already be familiar to foundation models; do not present results as proof of unseen-document generalization.

Measure retrieval evidence recall, citation locator validity, claim support precision, unsupported-claim detection recall, category completeness, abstention coverage, and verifier confusion matrices. Publish denominators, sample sizes, and results by real versus synthetic source. Also report median and tail latency, cost per review, and recovery from interrupted jobs. Compare a cited-answer baseline with the full verification pipeline.

## Milestones and acceptance evidence

1. Data and evidence foundation: a small attributed corpus, reproducible manifest, extraction report, and working source locators. Acceptance: fixtures open the correct passages; unsupported files fail visibly.
2. End-to-end review: one complete agreement review, persisted findings, citations, and reviewer corrections. Acceptance: reload preserves results and synthetic expected findings are reproducible.
3. Amendments and verification: linked evidence, explicit conflicts, and bounded retries. Acceptance: an unrelated amendment does not override a clause; changed termination language affects only its scope; worker restart does not duplicate completed findings.
4. Evaluation and product case study: frozen dataset, baseline comparison, cost report, failure analysis, and a short demo. Acceptance: commands reproduce reported metrics; no unmeasured accuracy or time-saving claims.

Target thresholds will be established after the baseline and label review, before evaluating the frozen set. Correct source resolution and no cross-bundle retrieval are release invariants, not average quality targets.

## Ownership and teaching practice

For every material decision, keep an architecture decision record with the problem, alternatives, choice, tradeoffs, evidence, and revisit condition. Explain new legal terms when they first affect behavior, using a contract example. Each milestone ends with what worked, what failed, and why the next investment is justified.

Builder discretion covers package layout, current stable dependency versions, parser selection after a sample extraction comparison, migration tooling, and component naming. Provider/model selection requires a measured development comparison and available credentials. No cloud resources, payments, publishing, or production claims are implied by this design.

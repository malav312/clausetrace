# ClauseTrace architecture decisions

## 001 React with TypeScript and Vite

Status: implemented, authorized by the user as an easier alternative to Angular.

The first product is a focused client-side review workspace. React provides quick component iteration, TypeScript checks API use, and Vite builds a small static client. Angular would align more closely with prior experience; Next.js would add server responsibilities already owned by Python. Revisit if server rendering or a larger application platform becomes necessary. Cost if wrong: frontend refactoring rather than changes to the evidence data model.

## 002 One Python application in two processes

Status: implemented.

The API records requests and durable jobs. The worker parses documents separately, so requests do not depend on parsing duration. A subprocess bounds parser runtime. A .NET API would add a cross-language boundary before a product need exists. Revisit when a real service ownership or integration requirement justifies it. Cost: less .NET demonstration, but simpler debugging.

## 003 PostgreSQL transaction boundaries

Status: implemented.

One database stores bundles, document metadata, jobs, findings, and review events. Bundle row locks serialize document changes and review starts. Workers claim jobs with SKIP LOCKED and a unique lease token; old workers cannot overwrite a newer claim. Jobs are at-least-once, not exactly-once. A unique review/job relation prevents duplicate completed reports. Revisit SQS when throughput and deployment require a separate broker.

## 004 Evidence and conclusions have different lifecycles

Status: implemented for text inspection; graphical PDF overlays pending.

Original bytes are content-addressed by SHA-256. Extracted blocks retain page coordinates or paragraph locators. Findings point to block IDs and quotes. A quote can be exact and still fail to support a claim, so citation validity and semantic support are distinct. HTML is converted into plain text; original HTML is downloaded as an attachment, not rendered in the application.

## 005 Establish a measurable baseline before live models

Status: implemented; model pipeline pending.

The reference scenario demonstrates supported, contradicted, and insufficient-evidence states with clearly labeled synthetic annotations. New documents use keyword candidate extraction and never receive an automatic support judgment. The 12-case fixture intentionally includes a missed paraphrase and an irrelevant notice match. These establish concrete reasons to test semantic retrieval and verification next. Cost: this increment is a workflow and evaluation foundation, not a completed AI review engine.

## 006 Human review is append-only

Status: implemented.

Accept, flag, and correct actions preserve original findings and chronological events. Requests include the review ID so a stale browser cannot apply an edit to a newer report. In local mode the actor is labeled Local reviewer; it is not enterprise authentication. Revisit identities and organization isolation before handling private contracts.

## 007 Data provenance before dataset scale

Status: official CUAD release acquired; candidates require curation.

Store source URL, release hash, attribution, and selection criteria. Candidate selection by filename is transparent but imperfect. Do not confuse a text derivative with the original PDF. Keep agreement families together in evaluation splits and disclose potential public-benchmark contamination. The next investment is reviewed examples, not a larger indiscriminate scrape.

## 008 Local-only deployment for this increment

Status: implemented.

API and UI bind to loopback. The local database accepts Unix-socket connections and rejects TCP connections. No secrets or client documents are needed for the synthetic reference. Hosted deployment requires authentication or a fixed-sample read-only design, upload restrictions, rate limits, and spend controls. No hosting account or paid resource was created.

export const glossary = [
  [
    "Termination for convenience",
    "A contractual right to end an agreement without establishing a breach, subject to its stated conditions.",
    "Capture who has the right, required notice, timing, and fees.",
  ],
  [
    "Termination for cause",
    "Ending an agreement because a specified trigger occurs, such as an uncured material breach.",
    "The document can define the trigger; it cannot prove that the trigger happened.",
  ],
  [
    "Cure period",
    "The time allowed to remedy a breach before specified consequences follow.",
    "Keep this separate from advance termination notice.",
  ],
  [
    "Non-renewal",
    "Preventing an agreement from continuing into its next term.",
    "A right not to renew is not necessarily a right to exit the current term.",
  ],
  [
    "Amendment",
    "An agreed change to an existing agreement.",
    "Check precisely which section changes. A later filing date alone does not make every prior clause obsolete.",
  ],
  [
    "Survival",
    "Certain obligations continue after the agreement ends.",
    "Look for payment, confidentiality, and other expressly continuing obligations.",
  ],
  [
    "Notice mechanics",
    "Contractual rules for giving notice, including how delivery and receipt work.",
    "A number of days is not enough to calculate a reliable deadline.",
  ],
  [
    "Evidence support",
    "Whether a passage actually establishes the specific claim being made.",
    "A real citation can still be irrelevant, incomplete, or contradictory.",
  ],
];
export const decisions = [
  [
    "01",
    "React + TypeScript",
    "A compact review workspace benefits from fast component iteration. Vite keeps the frontend independent of the Python service.",
    "Tradeoff: less direct reuse of Angular experience.",
  ],
  [
    "02",
    "One Python backend, two processes",
    "The HTTP API records work; a separate worker extracts documents. Slow parsing does not occupy the request lifecycle.",
    "Tradeoff: workers need leases, retries, and observable job state.",
  ],
  [
    "03",
    "PostgreSQL owns durable state",
    "Documents, jobs, findings, and human decisions share transactional boundaries. SKIP LOCKED supports safe job claiming.",
    "Tradeoff: a dedicated queue may become useful as workload grows.",
  ],
  [
    "04",
    "Source evidence is immutable",
    "File hashes identify original bytes. Source passages retain PDF coordinates or HTML paragraph locators.",
    "Tradeoff: extraction versions and originals consume storage.",
  ],
  [
    "05",
    "Baseline before model complexity",
    "New documents yield candidate passages with no inferred support verdict. The reference fixture teaches how real verification should behave.",
    "Next: benchmark a structured model pipeline against this baseline.",
  ],
  [
    "06",
    "Human corrections are append-only",
    "Accept, flag, and correct actions preserve the original finding and a chronological history.",
    "Tradeoff: the interface must distinguish evidence status from reviewer decisions.",
  ],
];

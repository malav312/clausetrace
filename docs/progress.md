# Initial workbench ledger

Plan: docs/superpowers/plans/2026-11-15-initial-workbench.md

Ruling: Execute locally in the new isolated project directory on feat/initial-workbench. No existing repository or branch to protect.
Ruling: React replaces Angular under explicit user authorization; preserve backend design.
Ruling: Deliver the first working increment with documented future milestones, not unsupported claims of full production or benchmark completeness.
Pre-flight: evidence IDs produced in task 1 are scoped by document and bundle in task 2; task 3 uses the server's IDs. No shared-interface conflicts.
Task 1: complete — seven extraction/citation tests RED→GREEN. Actual parser retains PDF coordinates; HTML active content is removed. Parser subprocess has CPU and wall-clock bounds.
Task 2: complete for extractive increment — three PostgreSQL API tests RED→GREEN; 10 backend tests passed. Job storage and review corrections survive application restarts.
Task 3: component tests RED→GREEN; 3 frontend tests passed; TypeScript and Vite production build passed. Browser verification pending.
Ruling: Live model integration remains next milestone. Current uploaded documents get an honestly labeled extractive baseline; no provider credential or benchmark has been established. Cost: this increment is not yet autonomous AI review.
Final review: independent read-only reviewer examined code and identified three important issues. All reproduced with failing tests: mixed parent/child HTML text loss; upload errors erased by refresh; terminal review failures hidden. Fixed all three and verified targeted tests green.
Final: fixed stale report acceptance — a new uploaded document now blocks decisions server-side until extraction reruns; RED→GREEN integration test.
Final: fixed source navigation moving the outer page — evidence scroll is confined to its own pane; browser citation switch observed constant page scroll once the control was visible.
Final: Ruling: narrow-screen navigation is a functional issue, not only polish; add a compact review/source/history selector and review switcher. Cost: an extra small navigation surface to maintain.
Final: minor (deferred): same-bundle overlapping refresh responses can transiently display an older snapshot; persisted database state is unaffected. Sequence refreshes in the next UI iteration.
Final: minor (deferred): search/status filters reset on reload; reviewer decisions persist. Persist filter preferences later.
Final: Ruling: deferred LLM verification, semantic retrieval, graphical PDF overlays, SEC bundle acquisition, qualified evaluation, and enterprise hosting remain outside this first increment. No accuracy or production-readiness claims are made; cost is that these capabilities still need implementation.
Final: lease recovery, replacement-worker success fencing, stale-worker failure fencing, exhausted attempts, and cross-bundle original-download isolation are covered by additional integration tests.
Task 4: official 510-contract CUAD release downloaded; 25 candidates inventoried; one hosting agreement inspected and imported as a labeled text derivative. Synthetic baseline report records 10/12 candidate-presence decisions and two explicit failures.
Final: compact mobile navigation test RED→GREEN; browser checked at 390px with no horizontal overflow and source-library access intact.
Final: 17 backend tests and 8 frontend tests pass. TypeScript and production build pass. Upstream PyMuPDF/Starlette deprecation warnings remain; no application test failures.
Final: browser verified sample citation selection, correction persistence/history, and responsive source navigation. A public CUAD text derivative was ingested and reviewed through the real API/worker.
Final: local repository retained on feat/initial-workbench; no remote, merge, cloud resource, or deployment was created.

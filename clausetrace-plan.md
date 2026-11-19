# ClauseTrace: what next

Based on `feat/initial-workbench` at `9466c35`.

## Where it stands

Already strong. Most "AI demo" repos don't have these:

- A frozen, hash-locked corpus: 15 families, 64 questions, a dev/reserved split by family, gold evidence spans with SHA-256 hashes, `must_not_claim` traps and answerability classes.
- A bounded model runner with a strict schema, exact-quote validation, prompt and request hashes, cost preflight, no silent retries and an `ai_attempts` audit table.
- An honest README that already says what is not measured.

The gap is one thing: **nothing scores model output against the gold cases.**
- `scripts/evaluate.py` only covers the 12-case keyword fixture.
- `run_ai_pilot.py` dumps outputs next to the labels and stops at "requires human adjudication".

So it has a dataset and a runner, but no harness. That missing piece is what makes it read as a workbench rather than an eval project.

## The core idea

Reframe the repo as **an eval harness for evidence-grounded legal extraction, with a reviewer workbench as its UI**. Every claim the UI makes should trace back to a scored, versioned run.

---

## Phase 1: Close the eval loop (highest leverage)

**1.1 Pure pipeline entry point**
- Add `clausetrace/pipeline.py`: `run(bundle_docs, config) -> Draft`.
- The app worker and the harness both call it, with no HTTP or DB inside.
- `config` = provider, model, prompt version, retrieval on/off, reasoning effort.

**1.2 Provider abstraction**
- Today the provider is hardwired to the OpenAI Responses API.
- Add a small `Provider` protocol with `openai` and `anthropic` implementations, plus a `replay` provider that reads cached responses from disk.
- Replay is what makes CI free and deterministic.
- Comparing two or three model families is what makes this read as a harness.

**1.3 Case-to-finding mapping (open question)**
- Cases use categories like `convenience`, `non_renewal` and `payments`. The model emits 8 title-cased categories.
- Write an explicit mapping table, and decide what `payments` scores against.
- Alternative: switch the harness to question-level prompting, one question → one answer. That matches the cases 1:1 and is easier to score.
- **This is the first decision to make.**

**1.4 Scorers in `clausetrace/eval/scorers.py`, each independent and versioned**

| Scorer | Kind | What it measures |
|---|---|---|
| `answerability` | deterministic | 4-class match (answerable / ambiguous / not_found / needs_external_facts); confusion matrix |
| `evidence_overlap` | deterministic | char-offset IoU / recall of cited quotes vs gold spans (offsets are already in the canonical text) |
| `citation_integrity` | deterministic | already exists as a hard gate; report the rate instead of only failing |
| `abstention` | deterministic | penalize a confident answer when gold is not_found / needs_external_facts more than an abstention when gold is answerable |
| `must_not_claim` | LLM judge | did the answer assert any listed trap? (binary per trap) |
| `answer_correctness` | LLM judge | rubric vs `expected_answer`: correct / partial / wrong / unsupported |
| `support` | LLM judge (Phase 3 verifier) | does the cited quote actually entail the claim? |

- The judge prompts get their own version and hash, like the review prompt.
- Judges run on a different model family than the one being judged.

**1.5 Run store**
- `scripts/eval.py --split dev --config configs/gpt-mini.yaml`
- Writes `eval/runs/<ts>-<config-hash>/`, containing:
  - `config.json`
  - `outputs.jsonl` (raw + parsed)
  - `scores.jsonl` (per case × scorer)
  - `summary.json` (aggregates with bootstrap 95% CIs, since n=44 is small)
  - cost
- Commit only summaries. Outputs that contain CUAD text stay ignored, so the README's no-redistribution stance holds.

**1.6 `scripts/compare.py A B`**
- Per-scorer deltas, plus a list of cases that flipped. This is the regression view.

**Exit:** one command produces a scored, reproducible dev-split report for 2+ models, and the README shows a results table with CIs.

## Phase 2: Make the labels trustworthy

- **Adjudication UI:** reuse the existing accept/flag/correct flow on gold cases instead of model drafts. Write reviewer decisions back to a new corpus version (`v1` → `v1.1`, re-freeze hashes).
- **Judge calibration:** hand-label ~40 judge decisions, then report judge-vs-human agreement (Cohen's κ) in the README. An unvalidated LLM judge is the most common credibility hole in eval projects.
- **Second annotator**, even a friend with legal training, on a subset. Report inter-annotator agreement.
- **Reserved split, run once** per frozen pipeline version. Log every reserved run, so tuning against it is visibly impossible.

## Phase 3: Claim-support verification (already the README's next milestone)

- Split the draft into atomic claims, then verify each against its cited quote (supported / partial / contradicted / unsupported).
- Surface this per claim in the UI. The six reference findings currently show "unassessed"; this fills that in.
- Score the verifier itself with the `support` scorer against human-labeled claims. **A verifier with a measured error rate is the headline feature.**

## Phase 4: Experiments that make good README sections

Each one is a config diff + run + compare.
- Full bundle vs retrieval (already milestone 3).
- With amendments vs base only: does the model correctly apply precedence?
- Prompt v1 vs v2, and reasoning effort low vs medium (cost/quality curve).
- **Robustness:** prompt-injection text planted in a contract. The instructions already defend against this, but nothing tests it. Paraphrased clauses and OCR noise are other cases.
- **Contamination probe:** CUAD is public. Compare against the synthetic Northstar-style fixtures, which the model can't have memorized.

## Phase 5: Harness visible in the product

- **Evals tab:**
  - Run history table (model, prompt, split, scores with CIs, cost, date).
  - Run diff.
  - Failure browser: click a failing case to open it in the evidence view, with gold span and model citation overlaid in two colors.
- **Per-finding provenance:** "model X, prompt v1 (hash), dev-split answer accuracy 0.71 [0.58–0.82]". Use this instead of vague confidence.
- **CI:** GitHub Action runs `./scripts/check.sh` and a replay-provider eval on the dev split. It fails on regression beyond a threshold, at zero API cost.

## Phase 6: Design (from the design brief, direction A "The Record")

The current UI is less sloppy than feared: green palette, DM Sans/Manrope, a real app shell. The remaining tells:

- **Marketing chrome:** "CONTRACT INTELLIGENCE — EVIDENCE" eyebrow, page heading, stat-icon tiles, live-dot "version" badge, sidebar note. Remove them; the first screen should be the working surface.
- **`App.tsx` is 863 lines and `styles.css` is 1,590.** Split App into routes/views (Library, Review, Evals) before restyling, or the redesign will fight the code.
- Apply the brief's type pairing, palette tokens and anti-slop rules:
  - radius ≤ 4px
  - hairlines instead of cards
  - no shadows
  - small-caps status
  - no "AI" labels: say "Model draft" or "Human-reviewed"
- Evidence view as a document with margin annotations (Hypothes.is / Readwise style), not cards beside text.
- Do the Evals tab in the new style from day one.

## Phase 7: Later / only if justified

- Original PDFs and coordinate highlighting (milestone 4).
- More amendment families: the hardest and most interesting failure mode.
- Auth and multi-user, only after reviewer interviews (milestone 5).

---

## Suggested order

1. Decide 1.3 (category mapping vs question-level prompting).
2. 1.1 + 1.2 + replay provider.
3. Deterministic scorers + run store + compare → first README results table.
4. LLM judges + calibration set.
5. Evals tab + CI.
6. Design pass (split App first).
7. Phase 3 verifier, then Phase 4 experiments.

## Brainstorm: other angles worth considering

- **Name the benchmark.** e.g. "TermTrace-64": a small, honest, versioned dataset card on Hugging Face, with CC BY attribution to CUAD. Spans only, no redistributed text.
- **Error taxonomy** as a first-class output: wrong party, notice ≠ cure confusion, non-renewal vs convenience, amendment precedence, hallucinated condition. The cases' `must_not_claim` already encode most of these. Tag them and report a per-type failure rate.
- **Cost-per-correct-answer** as a headline metric next to accuracy.
- **Inspect AI port:** wrap the cases as an Inspect `Task` so others can run it with `inspect eval`. That's cheap reach in the eval community.
- **"Disagree with the model" loop:** every reviewer correction in the app becomes a candidate eval case (with consent), so the dataset grows from use.

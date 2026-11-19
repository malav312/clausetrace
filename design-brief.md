# Design brief: legal AI evidence-verification workbench

Research only. No code was touched.

**Method note.** The built-in browser refused http://127.0.0.1:5173/, so the "current state" critique below comes from the description in the task, not from a screenshot. Reference notes marked **[searched]** come from this session's web searches (documentation and release notes). Notes marked **[from knowledge]** are from general familiarity with the product and were not re-fetched. Treat those as leads to check against the live product before copying anything.

## 1. What makes the current UI read as AI slop

Based on the description only:

- Default shadcn/Tailwind surfaces: the same rounded-xl card, the same grey border and the same Inter, which says "template".
- Purple/blue gradients and glows. They signal a consumer AI product, not a legal instrument.
- Rounded cards around everything. Nothing has a hierarchy, because a card around every element means no element is emphasised.
- Emoji and sparkle icons. A lawyer will read a sparkle as "the AI did magic", which is the opposite of "verified".
- A centered hero layout. A workbench is a working surface, not a landing page.
- Probably also: status shown as colored pills with no definition behind them, and confidence shown as a bare percentage. Check both.

The core problem is that the UI sells AI. A legal tool should show its evidence and let the user audit it.

## 2. Reference products and what to steal

| # | Reference | Steal | Source |
|---|-----------|-------|--------|
| 1 | **Inspect AI log viewer** (UK AISI) | A sample list on the left. The right side holds transcript, scorer verdict, explanation and metadata. Scores shown as a sortable grid or as chips. Filter to "incorrect only". This is the model for a verdict-per-claim review. **[searched]** | https://inspect.aisi.org.uk/log-viewer.html |
| 2 | **Braintrust** experiment comparison | Experiments as columns and scores as rows. Best and worst highlighted per row. A grade per comparison (Improvement, Regression, Tradeoff, Tie). A diff toggle that opens a character-level diff for one row. Use for the harness view (run A vs run B). **[searched]** | https://www.braintrust.dev/docs/evaluate/compare-experiments |
| 3 | **Everlaw** review window | A collapsible coding panel beside the document, driven from the keyboard (space toggles). A separate hit-highlighting panel. Suggested categories pinned in a summary bar, so the reviewer rarely hunts through a form. **[searched]** | https://support.everlaw.com/hc/en-us/articles/204791759 and https://www.everlaw.com/blog/ediscovery-software/full-screen-review-mode/ |
| 4 | **Relativity** review interface | Configurable cards around the document viewer. Persistent highlight sets that can each be toggled. A coding layout that can swap sides. Save & Next as the core loop. **[searched]** | https://help.relativity.com/RelativityOne/Content/Solutions/Reviewing_documents_in_Relativity.htm |
| 5 | **Harvey** (Vault, review tables) | Sentence-level citations. Cell-level citations in spreadsheets. Review tables with one row per finding, a source paragraph reference and the extracted text. Small source chips rather than footnote-style links. Note: no official page found describing click-to-highlight behaviour, so verify with a demo. **[searched]** | https://www.harvey.ai/blog/the-brief-november-2025 and https://releases.sh/harvey/release-notes |
| 6 | **Hypothes.is** | Highlights anchored to a text quote selector, with the note in a side rail. The highlight survives reflow because it is stored as quote plus context. **[from knowledge]** | https://web.hypothes.is/ and https://www.w3.org/TR/annotation-model/ |
| 7 | **Linear** | Density with calm. Small type, tight rows, one accent, keyboard-first, status as small glyph plus text rather than big pills. **[from knowledge]** | https://linear.app/ and https://linear.app/now/how-we-redesigned-the-linear-ui |
| 8 | **Bloomberg Terminal** | Dense multi-pane layout, monospaced tabular numbers, and a restrained use of amber/black. Information first, no ornament. **[from knowledge]** | https://www.bloomberg.com/ux/ (design-team writing) |
| 9 | **Arize Phoenix** | Trace tree on the left, span detail on the right, evaluation labels attached to spans. A good template for "claim → evidence → check" as a tree. **[from knowledge]** | https://docs.arize.com/phoenix |
| 10 | **Honeycomb** | Heatmap and BubbleUp: compare a selected set against the baseline to find what is different. Applicable to "where do verdicts disagree". **[from knowledge]** | https://www.honeycomb.io/ |
| 11 | **Practical Typography / Typography for Lawyers** (Butterick) | Court-filing typography: serif body, generous leading, proper small caps and numerals. The US Supreme Court uses Century Schoolbook. The Fifth Circuit moved to Equity. Century Schoolbook is on his "generally tolerable" list. **[searched]** | https://typographyforlawyers.com/introduction.html and https://daringfireball.net/2026/05/the_fonts_of_the_us_federal_courts |
| 12 | **Tufte CSS** and Tufte-style tables | Sidenotes in the margin instead of popovers, no gridlines, thin rules only, small multiples. The search returned nothing on this; link is from knowledge. **[from knowledge]** | https://edwardtufte.github.io/tufte-css/ |

Also worth a look but not researched: Bluebook citation form (use it for how citations render in the UI), Clio and CoCounsel (consumer-grade legal chrome, probably what *not* to copy).

## 3. Three visual directions

### A. "The Record" (recommended)
Print-inspired. Reads like a court exhibit or a well-set legal brief on a screen.
- Warm off-white paper ground, ink-black text, hairline rules instead of cards.
- Serif for document text and claims. Sans or mono only for metadata and numbers.
- Evidence highlighted the way a lawyer marks a page: a soft background wash with a thin underline, not a colored glow.
- Verdicts are small-caps text labels plus a small glyph. They are never big colored pills.
- Margin notes (Tufte-style) hold citations, provenance and confidence.
- Best fit for the "credible to lawyers" goal. Risk: can feel dry if the density is not handled well.

### B. "The Terminal"
Bloomberg/Linear-inspired. Dense, dark or near-black, monospaced numerals.
- Multi-pane, keyboard-first. Rows of claims with tabular columns.
- One amber accent plus semantic green/red/grey.
- Best fit for the AI-eval/harness story. Risk: reads as trading software, and dark mode hurts long reading of source documents.

### C. "The Lab Notebook"
Eval-dashboard-inspired (Braintrust, Inspect, Phoenix). Light, neutral, tables and diffs everywhere.
- Run comparison, score deltas, per-row diffs, a trace tree.
- Cool grey ground, one blue-black accent, monospace for IDs and spans.
- Best for the harness half of the project. Risk: it undersells the legal half and may look like every other eval tool.

## 4. Type pairing

Primary recommendation (all free, so no licensing problem for a portfolio project):

| Role | Font | Why |
|------|------|-----|
| Document text, claims, headings | **Source Serif 4** (or **Newsreader**) | Screen-optimised, has optical sizes, true small caps and tabular lining figures available. Courts use Century/Equity-class faces, and this sits in the same family of taste. |
| UI labels, tables, controls | **IBM Plex Sans** | Neutral, slightly technical, readable at 12–13px. Not Inter, which signals "template". |
| IDs, hashes, spans, numbers in tables | **IBM Plex Mono** (or JetBrains Mono) | Same family as the sans, so metrics line up. |

Paid alternative if budget allows: **Equity** (Butterick) for body, **Berkeley Mono** for data.

Rules: body 16–17px at 1.5 leading for documents, 12–13px for UI. Use `font-variant-numeric: tabular-nums` in every table. Use small caps (`font-variant-caps: all-small-caps` or `c2sc`) for verdict labels and section headings. Check that Source Serif 4 on Google Fonts ships small caps before relying on it. If it does not, use letter-spaced uppercase at 11px.

## 5. Palette (direction A)

Restrained: one ink, one paper, one accent, and verdict colors that are desaturated and used only on small marks.

| Role | Hex | Use |
|------|-----|-----|
| Paper | `#FAF8F3` | Page background |
| Paper-2 | `#F2EEE5` | Side rails, table zebra (sparingly) |
| Rule | `#D9D3C4` | Hairlines |
| Ink | `#1B1A17` | Body text |
| Ink-2 | `#5B574D` | Metadata, secondary text |
| Accent (oxblood) | `#7A1F2B` | Links, selection, primary action. The only brand color. |
| Supported | `#2F6B4F` | Verdict mark and label |
| Contradicted | `#A4262C` | Verdict mark and label |
| Unverifiable | `#8A6A1F` | Verdict mark and label (ochre, not grey, so it is not read as "disabled") |
| Highlight wash | `#F3E3A3` at 60% | Source-span highlight |
| Contradiction wash | `#EBC9C5` at 60% | Span that conflicts with the claim |

Contrast check: verdict colors on `#FAF8F3` should reach 4.5:1 as text. Run each through a checker before committing, since these were chosen by eye. Never use color alone for a verdict. Always pair it with the label and glyph.

Dark mode is optional. If added, derive it from the same tokens (ink and paper swapped, washes at lower opacity) rather than designing a second system.

## 6. Layout and density principles

1. **Three-pane workbench, not cards.** Left: claim list. Centre: source document with spans. Right: evidence and verdict for the selected claim. Separated by hairlines, not shadows.
2. **Every claim is a row**, not a card. Columns: number, claim text (truncated), verdict, confidence, source count.
3. **Click a claim, the source scrolls and the span highlights.** Click a span, the claim list selects. Two-way linking is the central interaction, as in Everlaw hit-highlighting and Hypothes.is anchoring.
4. **Margin notes for provenance.** Document name, page and paragraph, retrieval time, and which model or check produced the verdict sit in the margin next to the text they qualify.
5. **Show the reasoning chain, collapsed by default.** Like the Inspect sample view: verdict first, explanation one click away, raw transcript two clicks away.
6. **Confidence is not a percentage.** Show it as a small ordinal (Low / Medium / High) with the basis in a tooltip or margin note, or as a calibration-labelled number if the harness actually measures calibration. A bare "87%" with no basis is the AI-slop version.
7. **Diff states borrowed from Braintrust.** When comparing two runs, show verdict changes as `Supported → Contradicted` with the same hairline style, plus a count of regressions at the top.
8. **Keyboard first.** J/K to move between claims, S/C/U to set a verdict, space to toggle the evidence panel, as in Everlaw.
9. **Density.** 28–32px table rows, 12–13px UI text, 16px reading text, 8px spacing grid. Whitespace comes from margins, not padding inside boxes.
10. **Left-aligned, fixed-width reading column** (about 65–72ch) for documents. No centered hero anywhere.

## 7. Anti-slop rules for this app (what to remove)

1. Remove every gradient, glow, glassmorphism and blurred blob.
2. Remove the purple/blue default palette. Replace it with the tokens above.
3. Remove emoji and sparkle icons everywhere. Use a thin-stroke icon set (Lucide at 1.25 stroke, or none at all) and prefer text labels.
4. Cap border radius at 2–4px. No `rounded-xl` or `rounded-2xl`.
5. Delete card wrappers. A region gets a hairline rule, not a box with shadow.
6. Remove shadows, except one for popovers.
7. Remove big colored status pills. Use small caps text plus a 8px glyph.
8. Remove centered hero headings, taglines and "Powered by AI" language. The first screen is the working surface.
9. Replace Inter and the default shadcn font stack.
10. Remove skeleton shimmer and bouncing/typing animations. Use static "Running…" text with elapsed time.
11. Remove marketing-style empty states. An empty state says what is missing and the one next action, in one line.
12. Remove "AI" as a label on UI elements. Name what it is: "Model-generated", "Rule-based check", "Human-reviewed".
13. Remove unexplained scores. Every number needs a basis the user can open.
14. Remove toasts that celebrate ("Success! 🎉"). Use a plain status line.
15. Do not invent legal formality. Use real Bluebook-style citation formatting only if the app actually produces it. Fake "Exhibit A" chrome is a different kind of slop.

## 8. Five screens to redesign first

1. **Claim verification workbench** (the core three-pane view): claim list, source with highlighted spans, verdict and evidence panel. If this one is right, the rest follows.
2. **Evidence/source viewer with span highlighting**: reading column, margin notes, support and contradiction washes, the pinned quote with page and paragraph.
3. **Verdict detail**: label, one-line rationale, evidence list, confidence with its basis, and the expandable reasoning and transcript (Inspect-style).
4. **Run results / summary table**: counts by verdict, a sortable claim table, filter to "contradicted" and "unverifiable", and an export.
5. **Run comparison (the harness view)**: two runs as columns (Braintrust-style), verdict deltas, regressions listed first, and a per-claim diff.

Later: document intake and provenance log, settings.

## 9. Top recommendation

Go with **Direction A, "The Record"**, borrowing the density and keyboard model of Linear/Everlaw and the comparison grid of Braintrust for screen 5. It is the most credible to a legal audience and the most distinctive among AI tools, and it needs no extra assets beyond free fonts. Pair Source Serif 4 with IBM Plex Sans/Mono, use paper and ink with a single oxblood accent, and start with screen 1 because it fixes the layout and tokens for everything else.

## Source links (consolidated)

- Inspect log viewer: https://inspect.aisi.org.uk/log-viewer.html
- Braintrust compare experiments: https://www.braintrust.dev/docs/evaluate/compare-experiments
- Everlaw review window: https://support.everlaw.com/hc/en-us/articles/204791759
- Everlaw full screen review: https://www.everlaw.com/blog/ediscovery-software/full-screen-review-mode/
- Relativity review interface: https://help.relativity.com/RelativityOne/Content/Solutions/Reviewing_documents_in_Relativity.htm
- Harvey brief: https://www.harvey.ai/blog/the-brief-november-2025
- Harvey release notes: https://releases.sh/harvey/release-notes
- Typography for Lawyers: https://typographyforlawyers.com/introduction.html
- Federal court fonts: https://daringfireball.net/2026/05/the_fonts_of_the_us_federal_courts
- Not re-fetched (from knowledge): Hypothes.is https://web.hypothes.is/, W3C Web Annotation https://www.w3.org/TR/annotation-model/, Linear https://linear.app/, Arize Phoenix https://docs.arize.com/phoenix, Honeycomb https://www.honeycomb.io/, Tufte CSS https://edwardtufte.github.io/tufte-css/

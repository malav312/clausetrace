import { Fragment, useEffect, useMemo, useState } from "react";
import { AlertTriangle, LoaderCircle } from "lucide-react";
import { api } from "../api";
import type { EvalOverview, EvalRun, Interval } from "../types";

const METRICS: { key: string; label: string; help: string; lowerIsBetter?: boolean }[] = [
  { key: "answerability_accuracy", label: "Answer type correct", help: "Answerable, ambiguous, not found or needs outside facts, matched to the label." },
  { key: "overclaim_rate", label: "Answered when it should decline", help: "Share of not-found and outside-facts questions the model answered anyway.", lowerIsBetter: true },
  { key: "evidence_hit_rate", label: "Cited the gold passage", help: "At least one citation overlaps the labelled evidence." },
  { key: "evidence_recall", label: "Gold passage covered", help: "Share of the labelled evidence characters that were cited." },
  { key: "evidence_precision", label: "Citations inside gold", help: "Share of cited characters that fall inside the labelled evidence." },
  { key: "citation_integrity", label: "Quotes found in source", help: "Quotes that appear in the document, allowing whitespace-only differences." },
  { key: "citation_exact_rate", label: "Quotes exact to the character", help: "The strict view of the same check." },
];

export const modelName = (model: string) => {
  const part = model.split("-")[1];
  return part ? part[0].toUpperCase() + part.slice(1) : model;
};
const label = (s: string | null) => (s ? s.replaceAll("_", " ") : "no answer");
const fmt = (v: number | null | undefined, digits = 2) => (v == null ? "—" : v.toFixed(digits));

function Range({ ci, lowerIsBetter }: { ci?: Interval; lowerIsBetter?: boolean }) {
  if (!ci || ci.mean == null) return <span className="ev-muted">—</span>;
  const pct = (v: number | null) => `${Math.max(0, Math.min(1, v ?? 0)) * 100}%`;
  return (
    <span className="ev-range" title={`95% interval ${fmt(ci.low)}–${fmt(ci.high)}, n=${ci.n}`}>
      <strong>{fmt(ci.mean)}</strong>
      <span className="ev-bar" aria-hidden="true">
        <span className="ev-bar-ci" style={{ left: pct(ci.low), width: `calc(${pct(ci.high)} - ${pct(ci.low)})` }} />
        <span className={`ev-bar-dot ${lowerIsBetter ? "lower" : ""}`} style={{ left: pct(ci.mean) }} />
      </span>
      <small>
        {fmt(ci.low)}–{fmt(ci.high)}
      </small>
    </span>
  );
}

export function Evals() {
  const [data, setData] = useState<EvalOverview | null>(null);
  const [error, setError] = useState("");
  const [missesOnly, setMissesOnly] = useState(true);
  const [open, setOpen] = useState("");

  useEffect(() => {
    api<EvalOverview>("/evals").then(setData, (e: Error) => setError(e.message));
  }, []);

  const current = useMemo(
    () => (data?.runs.filter((r) => r.current) ?? []).sort((a, b) => (a.cost_usd ?? 0) - (b.cost_usd ?? 0)),
    [data],
  );
  const devIds = useMemo(() => [...new Set(current.flatMap((r) => Object.keys(r.scores)))], [current]);
  const caseIds = useMemo(
    () => devIds.filter((id) => !missesOnly || current.some((r) => r.scores[id] && !r.scores[id].answerability_exact)),
    [devIds, current, missesOnly],
  );
  const reviewed = devIds.filter((id) => data?.cases[id]?.review_status === "human_reviewed").length;

  if (error)
    return (
      <div className="error-banner" role="alert">
        <AlertTriangle size={17} />
        {error}
      </div>
    );
  if (!data)
    return (
      <div className="loading">
        <LoaderCircle className="spin" />
        Loading evaluation runs…
      </div>
    );

  return (
    <div className="ev">
      <p className="ev-caveat">
        <AlertTriangle size={14} /> Scores measure agreement with the corpus labels on the development split, not
        legal accuracy.{" "}
        {reviewed === devIds.length
          ? `All ${reviewed} labels were confirmed by one human reviewer, without independent legal review.`
          : `${reviewed} of ${devIds.length} labels were confirmed by one human reviewer; the rest are agent drafts.`}{" "}
        Ranges are bootstrap 95% intervals.
      </p>

      <section className="ev-section">
        <div className="section-heading">
          <h2>Model comparison</h2>
        </div>
        <p className="ev-muted">
          Latest complete development run per model · corpus <code>{data.corpus_version}</code> · prompt{" "}
          <code>{data.prompt_version}</code> · scorer <code>{data.scorer_version}</code>
        </p>
        {current.length ? (
          <div className="ev-scroll">
            <table className="ev-table">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  {current.map((r) => (
                    <th scope="col" key={r.run_id}>
                      {modelName(r.model)}
                      <small>{r.effort ? `${r.effort} effort` : ""}</small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {METRICS.map((m) => (
                  <tr key={m.key}>
                    <th scope="row" title={m.help}>
                      {m.label}
                      {m.lowerIsBetter ? <small>lower is better</small> : null}
                    </th>
                    {current.map((r) => (
                      <td key={r.run_id}>
                        <Range ci={r.metrics[m.key]} lowerIsBetter={m.lowerIsBetter} />
                      </td>
                    ))}
                  </tr>
                ))}
                <tr>
                  <th scope="row">Cost</th>
                  {current.map((r) => (
                    <td key={r.run_id} className="ev-num">
                      ${fmt(r.cost_usd, 3)} <small>for {r.cases} questions</small>
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row">Mean latency</th>
                  {current.map((r) => (
                    <td key={r.run_id} className="ev-num">
                      {r.mean_latency_ms == null ? "—" : `${(r.mean_latency_ms / 1000).toFixed(1)} s`}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        ) : (
          <p className="ev-muted">No complete development runs for the current prompt and scorer yet.</p>
        )}
      </section>

      {current.length ? (
        <section className="ev-section">
          <div className="section-heading">
            <h2>
              Questions <span className="count">{caseIds.length}</span>
            </h2>
            <label className="ev-toggle">
              <input type="checkbox" checked={missesOnly} onChange={(e) => setMissesOnly(e.target.checked)} />
              Only questions a model got wrong
            </label>
          </div>
          <div className="ev-scroll">
            <table className="ev-table ev-grid">
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Label</th>
                  {current.map((r) => (
                    <th scope="col" key={r.run_id}>
                      {modelName(r.model)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {caseIds.map((id) => {
                  const c = data.cases[id];
                  const expanded = open === id;
                  return (
                    <Fragment key={id}>
                      <tr className={expanded ? "ev-open" : ""}>
                        <th scope="row">
                          <button className="ev-case" aria-expanded={expanded} onClick={() => setOpen(expanded ? "" : id)}>
                            <code>{id}</code>
                            <span>{c?.question}</span>
                          </button>
                        </th>
                        <td className="ev-label">
                          {label(c?.answerability ?? null)}
                          {c?.review_status === "human_reviewed" ? <small>human reviewed</small> : null}
                        </td>
                        {current.map((r) => {
                          const s = r.scores[id];
                          if (!s) return <td key={r.run_id} className="ev-muted">—</td>;
                          return (
                            <td key={r.run_id} className={s.answerability_exact ? "ev-pass" : "ev-fail"}>
                              <span aria-label={s.answerability_exact ? "correct" : "incorrect"}>
                                {s.answerability_exact ? "✓" : "✗"}
                              </span>{" "}
                              {s.answerability_exact ? "" : label(s.pred_answerability)}
                              <small>recall {s.evidence_recall == null ? "—" : `${Math.round(s.evidence_recall * 100)}%`}</small>
                            </td>
                          );
                        })}
                      </tr>
                      {expanded && c ? (
                        <tr className="ev-detail">
                          <td colSpan={2 + current.length}>
                            <dl>
                              <dt>Expected answer</dt>
                              <dd>{c.expected_answer}</dd>
                              <dt>Category</dt>
                              <dd>{label(c.category)}</dd>
                            </dl>
                            <p className="ev-muted">
                              Model answers and highlighted evidence are in the label review page:{" "}
                              <code>.venv/bin/python scripts/review_labels.py</code>
                            </p>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <section className="ev-section">
        <div className="section-heading">
          <h2>
            All runs <span className="count">{data.runs.length}</span>
          </h2>
        </div>
        <div className="ev-scroll">
          <table className="ev-table ev-history">
            <thead>
              <tr>
                <th scope="col">Run</th>
                <th scope="col">Model</th>
                <th scope="col">Corpus</th>
                <th scope="col">Prompt</th>
                <th scope="col">Scorer</th>
                <th scope="col">Questions</th>
                <th scope="col">Answer type</th>
                <th scope="col">Cost</th>
              </tr>
            </thead>
            <tbody>
              {data.runs.map((r: EvalRun) => (
                <tr key={r.run_id}>
                  <td>
                    <code>{r.run_id}</code>
                    {r.current ? <span className="ev-tag">compared</span> : null}
                    {r.replay ? <span className="ev-tag muted">re-score</span> : null}
                  </td>
                  <td>{modelName(r.model)}</td>
                  <td><code>{r.corpus_version?.replace("termination-corpus-", "")}</code></td>
                  <td><code>{r.prompt_version}</code></td>
                  <td><code>{r.scorer_version}</code></td>
                  <td className="ev-num">
                    {r.cases}
                    {r.cases !== r.planned_cases ? ` of ${r.planned_cases}` : ""}
                  </td>
                  <td className="ev-num">{fmt(r.metrics.answerability_accuracy?.mean)}</td>
                  <td className="ev-num">{r.replay ? "free" : `$${fmt(r.cost_usd, 4)}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  FileText,
  Download,
  Check,
  Flag,
  Pencil,
  ChevronDown,
  ArrowUpRight,
} from "lucide-react";
import type { Bundle, Finding, ReviewEvent } from "../types";
interface Props {
  bundle: Bundle;
  finding: Finding | undefined;
  blockId: string;
  onBlock: (id: string) => void;
  onDecision: (action: ReviewEvent["action"], note: string) => Promise<void>;
}
export function Evidence({
  bundle,
  finding,
  blockId,
  onBlock,
  onDecision,
}: Props) {
  const citedDoc = bundle.documents.find((d) =>
    d.blocks.some((b) => b.id === blockId),
  );
  const [manualDoc, setManualDoc] = useState("");
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const doc =
    bundle.documents.find((d) => d.id === (manualDoc || citedDoc?.id)) ||
    bundle.documents[0];
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    setManualDoc("");
  }, [blockId]);
  useEffect(() => {
    setNote("");
    setEditing(false);
    setError("");
  }, [finding?.id, bundle.review?.id]);
  useEffect(() => {
    const target = panel.current?.querySelector<HTMLElement>(
      '[data-selected="true"]',
    );
    if (target)
      panel.current?.scrollTo?.({
        top: target.offsetTop - 12,
        behavior: "smooth",
      });
  }, [blockId, doc?.id]);
  const event = bundle.events
    .filter(
      (e) => e.review_id === bundle.review?.id && e.finding_id === finding?.id,
    )
    .at(-1);
  async function save(action: ReviewEvent["action"]) {
    setSaving(true);
    setError("");
    try {
      await onDecision(action, note);
      setEditing(false);
      setNote("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <aside className="evidence-column" aria-label="Evidence inspector">
      <div className="section-heading">
        <div>
          <span className="eyebrow">THE SOURCE</span>
          <h2>
            <BookOpen size={19} /> Evidence inspector
          </h2>
        </div>
        <span className="live-dot" title="Original source text" />
      </div>
      <section className="source-panel">
        <div className="source-toolbar">
          <FileText size={17} />
          <select
            aria-label="Source document"
            value={doc?.id || ""}
            onChange={(e) => {
              setManualDoc(e.target.value);
            }}
          >
            {bundle.documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename}
              </option>
            ))}
          </select>
          <ChevronDown size={13} />
          {doc ? (
            <a
              aria-label="Download original document"
              href={`/api/bundles/${bundle.id}/documents/${doc.id}/original`}
            >
              <Download size={15} />
            </a>
          ) : null}
        </div>
        <div className="source-meta">
          <span>
            {doc?.role === "amendment" ? "AMENDMENT" : "BASE AGREEMENT"}
          </span>
          <span>
            {doc?.blocks.length || 0} passages · {doc?.status || "No document"}
          </span>
        </div>
        <div className="source-content" ref={panel}>
          {doc?.blocks.length ? (
            doc.blocks.map((b, i) => (
              <div
                key={b.id}
                className={`source-block ${b.id === blockId ? "highlighted" : ""}`}
                data-selected={b.id === blockId}
              >
                <button
                  className="locator"
                  onClick={() => onBlock(b.id)}
                  aria-label={`Inspect ${b.locator}`}
                >
                  {b.locator}
                  <ArrowUpRight size={10} />
                </button>
                {i === 0 ? <h3>{b.text}</h3> : <p>{b.text}</p>}
              </div>
            ))
          ) : (
            <div className="empty">
              <FileText size={25} />
              <p>
                {doc?.error ||
                  "Source passages appear after ingestion completes."}
              </p>
            </div>
          )}
        </div>
        <div className="source-footer">
          <span className="highlight-key" />
          Highlighted passage · Original wording preserved
        </div>
      </section>
      {finding ? (
        <section className="review-panel">
          <span className="eyebrow">REVIEWER’S DESK</span>
          <h3>{bundle.review?.mode === "model" ? "AI evidence rationale · unverified" : "What the evidence establishes"}</h3>
          <p>{finding.explanation}</p>
          {finding.answerability ? <p className="muted">AI assessment: {finding.answerability.replaceAll("_", " ")}</p> : null}
          {finding.details ? (
            <dl className="finding-details">
              {Object.entries(finding.details).filter(([, value]) => value).map(([key, value]) => (
                <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{value}</dd></div>
              ))}
            </dl>
          ) : null}
          {event ? (
            <div className="decision-note">
              <Check size={14} />
              <div>
                <strong>
                  {event.action === "accepted"
                    ? "Accepted"
                    : event.action === "flagged"
                      ? "Flagged for review"
                      : "Correction recorded"}
                </strong>
                {event.note ? <p>{event.note}</p> : null}
                <small>Local reviewer · Saved to review history</small>
              </div>
            </div>
          ) : null}
          {error ? (
            <p className="error" role="alert">
              {error}
            </p>
          ) : null}
          {editing ? (
            <div className="correction">
              <label htmlFor="correction-note">Your correction</label>
              <textarea
                id="correction-note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Explain what should change and why…"
              />
              <div className="actions">
                <button className="btn" onClick={() => setEditing(false)}>
                  Cancel
                </button>
                <button
                  className="btn primary"
                  disabled={saving || !note.trim()}
                  onClick={() => save("corrected")}
                >
                  Save correction
                </button>
              </div>
            </div>
          ) : (
            <div className="review-actions">
              <button
                disabled={saving || bundle.review_stale}
                onClick={() => save("accepted")}
              >
                <Check size={14} />
                Accept
              </button>
              <button
                disabled={saving || bundle.review_stale}
                onClick={() => save("flagged")}
              >
                <Flag size={14} />
                Flag
              </button>
              <button
                disabled={saving || bundle.review_stale}
                onClick={() => setEditing(true)}
              >
                <Pencil size={14} />
                Correct
              </button>
            </div>
          )}
          <p className="desk-footnote">
            Your decision is saved separately from the original finding.
          </p>
        </section>
      ) : null}
    </aside>
  );
}

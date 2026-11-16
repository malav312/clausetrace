import { useState } from "react";
import {
  Check,
  AlertTriangle,
  CircleHelp,
  ArrowUpRight,
  FileText,
  Flag,
  Search,
  CircleDashed,
} from "lucide-react";
import type { Finding, ReviewEvent, Status } from "../types";
export const statusLabels: Record<Status, string> = {
  supported: "Supported",
  contradicted: "Contradicted",
  insufficient: "Insufficient evidence",
  unassessed: "Not assessed",
};
export function StatusIcon({ status }: { status: Status }) {
  const Icon =
    status === "supported"
      ? Check
      : status === "contradicted"
        ? AlertTriangle
        : status === "insufficient"
          ? CircleHelp
          : CircleDashed;
  return <Icon size={13} />;
}
interface Props {
  findings: Finding[];
  selected: string;
  events: ReviewEvent[];
  onSelect: (id: string) => void;
  onCite: (block: string, finding: string) => void;
}
export function Findings({
  findings,
  selected,
  events,
  onSelect,
  onCite,
}: Props) {
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const visible = findings.filter(
    (f) =>
      (filter !== "attention" ||
        f.status === "contradicted" ||
        f.status === "insufficient") &&
      `${f.title} ${f.summary} ${f.category}`
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return (
    <section className="findings" aria-label="Review findings">
      <div className="section-heading">
        <div>
          <span className="eyebrow">THE REVIEW</span>
          <h2>
            Findings <span className="count">{findings.length}</span>
          </h2>
        </div>
        <span className="muted small">Select a finding to inspect</span>
      </div>
      <div className="filter-row">
        <div className="segmented">
          <button
            aria-pressed={filter === "all"}
            className={filter === "all" ? "active" : ""}
            onClick={() => setFilter("all")}
          >
            All findings
          </button>
          <button
            aria-pressed={filter === "attention"}
            className={filter === "attention" ? "active" : ""}
            onClick={() => setFilter("attention")}
          >
            Needs attention{" "}
            <span>
              {
                findings.filter(
                  (f) =>
                    f.status === "contradicted" || f.status === "insufficient",
                ).length
              }
            </span>
          </button>
        </div>
      </div>
      <label className="finding-search">
        <Search size={15} />
        <input
          aria-label="Search findings"
          placeholder="Find a clause or keyword…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {query ? (
          <button onClick={() => setQuery("")} aria-label="Clear search">
            ×
          </button>
        ) : null}
      </label>
      <div className="finding-list">
        {visible.map((f, index) => {
          const event = events.filter((e) => e.finding_id === f.id).at(-1);
          return (
            <article
              key={f.id}
              className={`finding-card ${selected === f.id ? "selected" : ""}`}
            >
              <div className="card-top">
                <span className="category">
                  <span className="finding-number">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  {f.category}
                </span>
                <span className={`badge ${f.status}`}>
                  <StatusIcon status={f.status} />
                  {statusLabels[f.status]}
                </span>
              </div>
              <button
                className="finding-title"
                onClick={() => onSelect(f.id)}
                aria-pressed={selected === f.id}
              >
                {f.title}
                <ArrowUpRight size={17} />
              </button>
              <p>{f.summary}</p>
              <div className="card-bottom">
                <div className="citations">
                  {f.citations.map((c, i) => (
                    <button
                      key={c.block_id}
                      aria-label={`Source ${i + 1} for ${f.title}`}
                      onClick={() => onCite(c.block_id, f.id)}
                    >
                      <FileText size={12} /> Source {i + 1}
                      <ArrowUpRight size={11} />
                    </button>
                  ))}
                </div>
                {event ? (
                  <span className="reviewed">
                    <Flag size={11} />
                    {event.action === "flagged"
                      ? "Flagged by reviewer"
                      : event.action === "accepted"
                        ? "Accepted by reviewer"
                        : "Corrected by reviewer"}
                  </span>
                ) : null}
              </div>
            </article>
          );
        })}
        {!visible.length ? (
          <div className="empty">
            <Search size={25} />
            <h3>No matching findings</h3>
            <p>Try a different search or return to all findings.</p>
          </div>
        ) : null}
      </div>
    </section>
  );
}

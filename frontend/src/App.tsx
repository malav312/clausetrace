import { useEffect, useRef, useState } from "react";
import {
  Layers,
  LayoutDashboard,
  Files,
  History,
  BookOpen,
  ArrowUpRight,
  Plus,
  ChevronRight,
  Download,
  Check,
  AlertTriangle,
  ShieldCheck,
  ArrowRight,
  LoaderCircle,
  FileText,
  Upload,
  GitBranch,
  X,
  RefreshCw,
} from "lucide-react";
import { api, json } from "./api";
import type { Bundle, BundleSummary, ReviewEvent } from "./types";
import { Findings } from "./components/Findings";
import { Evidence } from "./components/Evidence";
import { Modal } from "./components/Modal";
import { glossary, decisions } from "./content";

export default function App() {
  const [bundles, setBundles] = useState<BundleSummary[]>([]);
  const [id, setId] = useState("sample-northstar");
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [selected, setSelected] = useState("");
  const [blockId, setBlockId] = useState("");
  const [view, setView] = useState("review");
  const [modal, setModal] = useState("");
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [roles, setRoles] = useState<string[]>([]);
  const [uploadError, setUploadError] = useState("");
  const [loading, setLoading] = useState(true);
  const currentId = useRef(id);
  currentId.current = id;
  async function refresh(bid = id) {
    const data = await api<Bundle>(`/bundles/${bid}`);
    if (currentId.current !== bid) return;
    setBundle(data);
    return data;
  }
  async function loadList() {
    setBundles(await api<BundleSummary[]>("/bundles"));
  }
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setBundle(null);
    setError("");
    Promise.all([
      api<Bundle>(`/bundles/${id}`),
      api<BundleSummary[]>("/bundles"),
    ])
      .then(([data, list]) => {
        if (cancelled) return;
        setBundles(list);
        setBundle(data);
        const f = data.review?.findings[0];
        setSelected(f?.id || "");
        setBlockId(
          f?.citations[0]?.block_id || data.documents[0]?.blocks[0]?.id || "",
        );
      })
      .catch((e) => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [id]);
  const active = bundle?.jobs.some((j) =>
    ["queued", "running"].includes(j.state),
  );
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => {
      refresh().catch((e) => setError(e.message));
    }, 1200);
    return () => clearInterval(timer);
  }, [active, id]);
  useEffect(() => {
    if (
      bundle?.review &&
      !bundle.review.findings.some((f) => f.id === selected)
    ) {
      const f = bundle.review.findings[0];
      setSelected(f?.id || "");
      setBlockId(f?.citations[0]?.block_id || "");
    }
  }, [bundle?.review?.id]);
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(""), 3500);
    return () => clearTimeout(t);
  }, [toast]);
  const findings = bundle?.review?.findings || [];
  const finding = findings.find((f) => f.id === selected);
  const events =
    bundle?.events.filter((e) => e.review_id === bundle.review?.id) || [];
  const accepted = new Set(
    events
      .filter(
        (e) =>
          events.filter((x) => x.finding_id === e.finding_id).at(-1)?.action ===
          "accepted",
      )
      .map((e) => e.finding_id),
  ).size;
  function selectFinding(fid: string) {
    setSelected(fid);
    const f = findings.find((f) => f.id === fid);
    setBlockId(f?.citations[0]?.block_id || "");
  }
  async function decide(action: ReviewEvent["action"], note: string) {
    if (!bundle?.review || !finding) return;
    await api(
      `/bundles/${id}/findings/${finding.id}/events`,
      json({ review_id: bundle.review.id, action, note }),
    );
    await refresh();
    setToast("Reviewer decision saved.");
  }
  async function startReview() {
    setBusy(true);
    setError("");
    try {
      await api(`/bundles/${id}/reviews`, json({ mode: "extractive" }));
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function createReview(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setUploadError("");
    let createdId = "";
    try {
      const created = await api<BundleSummary>("/bundles", json({ title }));
      createdId = created.id;
      for (let i = 0; i < files.length; i++) {
        const form = new FormData();
        form.append("file", files[i]);
        form.append("role", roles[i] || "agreement");
        await api(`/bundles/${created.id}/documents`, {
          method: "POST",
          body: form,
        });
      }
      setModal("");
      setTitle("");
      setFiles([]);
      setRoles([]);
      setId(created.id);
      setView("review");
      await loadList();
    } catch (e) {
      const msg = (e as Error).message;
      if (createdId) {
        setModal("");
        setId(createdId);
        setView("documents");
        setToast(`Review created, but an upload failed: ${msg}`);
      } else setUploadError(msg);
    } finally {
      setBusy(false);
    }
  }
  async function addFiles(list: FileList | null) {
    if (!list || !bundle) return;
    setBusy(true);
    setError("");
    let failedFilename = "";
    try {
      for (const file of Array.from(list)) {
        failedFilename = file.name;
        const form = new FormData();
        form.append("file", file);
        await api(`/bundles/${id}/documents`, { method: "POST", body: form });
      }
      await refresh();
      await loadList();
    } catch (e) {
      await refresh().catch(() => undefined);
      setError(`${failedFilename}: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  }
  async function exportReview() {
    try {
      const data = await api(`/bundles/${id}/export`);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "clausetrace-review.json";
      a.click();
      URL.revokeObjectURL(url);
      setToast("Review exported with evidence and history.");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to review
      </a>
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="ClauseTrace home">
          <span className="brand-mark">
            <Layers size={21} />
          </span>
          ClauseTrace<span className="brand-dot">.</span>
        </a>
        <div className="workspace-label">
          <span className="avatar">MD</span>
          <div>
            Personal workspace<small>Local development</small>
          </div>
          <ChevronRight size={14} />
        </div>
        <p className="nav-label">WORKSPACE</p>
        <nav aria-label="Main navigation">
          <button
            className={view === "review" ? "active" : ""}
            onClick={() => setView("review")}
          >
            <LayoutDashboard size={17} />
            Review workspace
          </button>
          <button
            className={view === "documents" ? "active" : ""}
            onClick={() => setView("documents")}
          >
            <Files size={17} />
            Source library<span>{bundle?.documents.length || 0}</span>
          </button>
          <button
            className={view === "history" ? "active" : ""}
            onClick={() => setView("history")}
          >
            <History size={17} />
            Decision history
          </button>
        </nav>
        <div className="reviews-nav">
          <div className="nav-label">
            YOUR REVIEWS
            <button aria-label="Create review" onClick={() => setModal("new")}>
              <Plus size={14} />
            </button>
          </div>
          {bundles.slice(0, 7).map((b) => (
            <button
              key={b.id}
              onClick={() => {
                setId(b.id);
                setView("review");
              }}
              className={`bundle-link ${id === b.id ? "active" : ""}`}
            >
              <span className={`bundle-dot ${b.sample ? "sample" : ""}`} />
              <span>{b.title}</span>
              {b.sample ? <small>DEMO</small> : null}
            </button>
          ))}
          {bundles.length > 7 ? (
            <button className="text-button" onClick={() => setModal("reviews")}>
              View all reviews ({bundles.length})
            </button>
          ) : null}
        </div>
        <div className="sidebar-bottom">
          <div className="sidebar-note">
            <ShieldCheck size={20} />
            <strong>Evidence before conclusions.</strong>
            <p>Every finding deserves a source you can inspect.</p>
          </div>
          <button onClick={() => setModal("glossary")}>
            <BookOpen size={16} />
            Legal field guide
            <ArrowUpRight size={13} />
          </button>
          <button onClick={() => setModal("architecture")}>
            <GitBranch size={16} />
            Architecture decisions
            <ArrowUpRight size={13} />
          </button>
          <div className="version">
            <span className="live-dot" />
            Local prototype<span>v0.1</span>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>
              {view === "review"
                ? "Contract review"
                : view === "documents"
                  ? "Source library"
                  : "Decision history"}
            </strong>
          </div>
          <div className="topbar-right">
            <div className="compact-navigation">
              <select
                aria-label="Workspace section"
                value={view}
                onChange={(e) => setView(e.target.value)}
              >
                <option value="review">Review</option>
                <option value="documents">Sources</option>
                <option value="history">History</option>
              </select>
              <button className="btn" onClick={() => setModal("reviews")}>
                Reviews
              </button>
              <button
                className="icon-button"
                aria-label="Open legal field guide"
                onClick={() => setModal("glossary")}
              >
                <BookOpen size={16} />
              </button>
            </div>
            <span className="private-label">
              <ShieldCheck size={13} />
              Local & private
            </span>
            <span className="avatar small-avatar">MD</span>
          </div>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                CONTRACT INTELLIGENCE <span className="tiny-line" /> EVIDENCE
                WORKSPACE
              </div>
              <h1>
                {view === "review"
                  ? "Termination review"
                  : view === "documents"
                    ? "Source library"
                    : "Decision history"}
              </h1>
              <p>
                {view === "review"
                  ? "Understand the right to exit. Follow every finding to its source."
                  : view === "documents"
                    ? "Original documents, extraction status, and traceable passages."
                    : "Your review decisions, preserved alongside the original findings."}
              </p>
            </div>
            <div className="heading-actions">
              <button
                className="btn"
                disabled={!bundle?.review}
                onClick={exportReview}
              >
                <Download size={15} />
                Export review
              </button>
              <button className="btn primary" onClick={() => setModal("new")}>
                <Plus size={16} />
                New review
              </button>
            </div>
          </div>
          {error ? (
            <div className="error-banner" role="alert">
              <AlertTriangle size={17} />
              {error}
              <button
                className="text-button"
                onClick={() => {
                  refresh().catch((e) => setError(e.message));
                }}
              >
                Retry
              </button>
            </div>
          ) : null}
          {loading ? (
            <div className="loading">
              <LoaderCircle className="spin" />
              Loading your review…
            </div>
          ) : bundle ? (
            <>
              <div className="matter-bar">
                <span className="matter-icon">
                  <FileText size={21} />
                </span>
                <div>
                  <h2>{bundle.title}</h2>
                  <p>
                    {bundle.description || "Public document review"}
                    <span>•</span>
                    {bundle.documents.length} documents
                  </p>
                </div>
                <span
                  className={`matter-tag ${bundle.sample ? "" : "neutral"}`}
                >
                  {bundle.sample ? "SYNTHETIC SAMPLE" : "LOCAL REVIEW"}
                </span>
              </div>
              {view === "review" ? (
                <>
                  <div className="mode-banner">
                    <div className="mode-icon">
                      <ShieldCheck size={19} />
                    </div>
                    <div>
                      <strong>
                        {bundle.sample
                          ? "A reference review. An inspectable evidence trail."
                          : "Start with evidence. Assess every conclusion."}
                      </strong>
                      <p>
                        {bundle.sample
                          ? "Curated findings on synthetic documents. These labels illustrate the workflow; they are not AI-generated results."
                          : "Keyword extraction finds candidate passages. Support is not assessed automatically in this first release."}
                      </p>
                    </div>
                    <button onClick={() => setModal("architecture")}>
                      How it works
                      <ArrowRight size={15} />
                    </button>
                  </div>
                  {bundle.review_stale ? (
                    <div className="error-banner">
                      Documents changed since this report. Run extraction again
                      before reviewing findings.
                    </div>
                  ) : null}
                  <div className="stats">
                    <div>
                      <span className="stat-icon">
                        <FileText size={19} />
                      </span>
                      <div>
                        <strong>
                          {findings.length.toString().padStart(2, "0")}
                        </strong>
                        <span>Findings to inspect</span>
                      </div>
                    </div>
                    <div>
                      <span className="stat-icon green">
                        <Check size={19} />
                      </span>
                      <div>
                        <strong>
                          {findings
                            .filter((f) => f.status === "supported")
                            .length.toString()
                            .padStart(2, "0")}
                        </strong>
                        <span>
                          {bundle.sample
                            ? "Reference-supported"
                            : "Supported findings"}
                        </span>
                      </div>
                    </div>
                    <div>
                      <span className="stat-icon amber">
                        <AlertTriangle size={18} />
                      </span>
                      <div>
                        <strong>
                          {findings
                            .filter((f) =>
                              ["contradicted", "insufficient"].includes(
                                f.status,
                              ),
                            )
                            .length.toString()
                            .padStart(2, "0")}
                        </strong>
                        <span>Need closer review</span>
                      </div>
                    </div>
                    <div>
                      <span className="stat-icon">
                        <ShieldCheck size={19} />
                      </span>
                      <div>
                        <strong>
                          {accepted}
                          <small> / {findings.length}</small>
                        </strong>
                        <span>Accepted by you</span>
                      </div>
                    </div>
                  </div>
                  {bundle.jobs.find((j) => j.kind === "review")?.state ===
                  "failed" ? (
                    <div className="error-banner" role="alert">
                      <AlertTriangle size={17} />
                      <span>
                        Extraction failed:{" "}
                        {bundle.jobs.find((j) => j.kind === "review")?.error ||
                          "The background worker could not finish."}
                      </span>
                      <button
                        className="btn"
                        disabled={busy || active}
                        onClick={startReview}
                      >
                        Retry extraction
                      </button>
                    </div>
                  ) : null}
                  {active ? (
                    <div className="processing" role="status">
                      <LoaderCircle className="spin" size={17} />
                      Processing documents in the background. You can leave this
                      view and return.
                    </div>
                  ) : null}
                  {!bundle.sample ? (
                    <div className="run-row">
                      <span>
                        <span className="live-dot" />
                        {
                          bundle.documents.filter((d) => d.status === "ready")
                            .length
                        }{" "}
                        of {bundle.documents.length} documents ready
                      </span>
                      <button
                        className="btn primary"
                        disabled={
                          busy ||
                          active ||
                          !bundle.documents.length ||
                          bundle.documents.some((d) => d.status !== "ready")
                        }
                        onClick={startReview}
                      >
                        <RefreshCw size={14} />
                        Run evidence extraction
                      </button>
                    </div>
                  ) : null}
                  {findings.length ? (
                    <div className="review-grid">
                      <Findings
                        key={id}
                        findings={findings}
                        selected={selected}
                        events={events}
                        onSelect={selectFinding}
                        onCite={(block, fid) => {
                          setSelected(fid);
                          setBlockId(block);
                        }}
                      />
                      <Evidence
                        bundle={bundle}
                        finding={finding}
                        blockId={blockId}
                        onBlock={setBlockId}
                        onDecision={decide}
                      />
                    </div>
                  ) : (
                    <div className="empty large">
                      <Files size={35} />
                      <h2>Your evidence review starts here</h2>
                      <p>
                        {bundle.documents.length
                          ? "Wait for ingestion, then run evidence extraction."
                          : "Add a text-based PDF or HTML agreement to begin."}
                      </p>
                      <button
                        className="btn"
                        onClick={() => setView("documents")}
                      >
                        Open source library
                        <ArrowRight size={15} />
                      </button>
                    </div>
                  )}
                </>
              ) : view === "documents" ? (
                <section className="library">
                  <div className="section-heading">
                    <h2>
                      Documents{" "}
                      <span className="count">{bundle.documents.length}</span>
                    </h2>
                    {!bundle.sample ? (
                      <label className="btn">
                        <Upload size={15} />
                        Add documents
                        <input
                          type="file"
                          accept=".pdf,.html,.htm"
                          multiple
                          hidden
                          disabled={busy || active}
                          onChange={(e) => addFiles(e.target.files)}
                        />
                      </label>
                    ) : (
                      <span className="muted small">
                        Fixed synthetic reference bundle
                      </span>
                    )}
                  </div>
                  {bundle.documents.map((d) => (
                    <article className="document-row" key={d.id}>
                      <div className="document-icon">
                        <FileText size={23} />
                      </div>
                      <div>
                        <h3>{d.filename}</h3>
                        <p>
                          {d.role} · {d.blocks.length} passages ·{" "}
                          <span
                            className={d.status === "failed" ? "error" : ""}
                          >
                            {d.status}
                          </span>
                        </p>
                        {d.error ? <p className="error">{d.error}</p> : null}
                        <code title={d.sha256}>
                          SHA-256 {d.sha256.slice(0, 24)}…
                        </code>
                      </div>
                      <a
                        className="btn"
                        href={`/api/bundles/${id}/documents/${d.id}/original`}
                      >
                        <Download size={15} />
                        Original
                      </a>
                    </article>
                  ))}
                  {!bundle.documents.length ? (
                    <div className="empty">
                      <Upload size={30} />
                      <h3>Add your first agreement</h3>
                      <p>Text-based PDF or HTML · Up to 20 MB per file</p>
                    </div>
                  ) : null}
                  <p className="library-note">
                    <ShieldCheck size={16} />
                    Original bytes are retained unchanged. Evidence excerpts
                    link back to those documents.
                  </p>
                </section>
              ) : (
                <section className="history-list">
                  <div className="section-heading">
                    <h2>Review activity</h2>
                    <span className="muted small">
                      {bundle.events.length} saved decisions
                    </span>
                  </div>
                  {bundle.events.length ? (
                    [...bundle.events].reverse().map((e) => (
                      <article className="history-row" key={e.id}>
                        <span className="history-dot">
                          <Check size={14} />
                        </span>
                        <div>
                          <strong>
                            {e.action === "accepted"
                              ? "Finding accepted"
                              : e.action === "flagged"
                                ? "Finding flagged"
                                : "Correction recorded"}
                          </strong>
                          <p>
                            {findings.find((f) => f.id === e.finding_id)
                              ?.title || e.finding_id}
                          </p>
                          {e.note ? <blockquote>{e.note}</blockquote> : null}
                          <small>
                            {e.actor} ·{" "}
                            {new Date(e.created_at).toLocaleString()} ·{" "}
                            {e.review_id === bundle.review?.id
                              ? "Current review"
                              : "Earlier review"}
                          </small>
                        </div>
                      </article>
                    ))
                  ) : (
                    <div className="empty">
                      <History size={30} />
                      <h3>No decisions yet</h3>
                      <p>
                        Accept, flag, or correct a finding to begin your review
                        history.
                      </p>
                      <button className="btn" onClick={() => setView("review")}>
                        Return to review
                      </button>
                    </div>
                  )}
                </section>
              )}
              <footer className="page-footer">
                <span>
                  <Layers size={13} />
                  ClauseTrace · Evidence-backed contract review
                </span>
                <span>Document analysis, with human judgment.</span>
              </footer>
            </>
          ) : (
            <div className="empty">
              <h2>Could not load the workspace</h2>
              <p>
                Ensure the API and database are running, then refresh this page.
              </p>
            </div>
          )}
        </main>
      </div>
      {toast ? (
        <div className="toast" role="status">
          <Check size={16} />
          {toast}
          <button
            aria-label="Dismiss notification"
            onClick={() => setToast("")}
          >
            <X size={15} />
          </button>
        </div>
      ) : null}
      {modal === "new" ? (
        <Modal
          title="Start a new review"
          onClose={() => {
            if (!busy) setModal("");
          }}
        >
          <p className="modal-intro">
            Create a bundle of public or synthetic agreements. Files stay on
            this computer.
          </p>
          <form onSubmit={createReview}>
            <label className="field-label" htmlFor="review-title">
              Review name
            </label>
            <input
              id="review-title"
              className="text-input"
              required
              maxLength={160}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Acme supplier agreement"
            />
            <label className="upload-zone">
              <Upload size={28} />
              <strong>Choose contract documents</strong>
              <span>Text-based PDF or HTML · 20 MB each · Up to 10 files</span>
              <input
                aria-label="Choose documents"
                type="file"
                accept=".pdf,.html,.htm"
                multiple
                onChange={(e) => {
                  setFiles(Array.from(e.target.files || []));
                  setRoles(
                    Array.from(e.target.files || []).map((_, i) =>
                      i ? "amendment" : "agreement",
                    ),
                  );
                }}
              />
            </label>
            {files.map((f, i) => (
              <div className="upload-file" key={`${f.name}-${i}`}>
                <FileText size={16} />
                <span>{f.name}</span>
                <select
                  aria-label={`Role for ${f.name}`}
                  value={roles[i] || "agreement"}
                  onChange={(e) =>
                    setRoles((r) =>
                      r.map((v, j) => (j === i ? e.target.value : v)),
                    )
                  }
                >
                  <option value="agreement">Agreement</option>
                  <option value="amendment">Amendment</option>
                </select>
              </div>
            ))}
            <p className="small muted">
              Document roles organize the bundle; they do not establish
              amendment precedence. The initial engine extracts candidate
              evidence, not legal conclusions.
            </p>
            {uploadError ? (
              <p className="error" role="alert">
                {uploadError}
              </p>
            ) : null}
            <div className="modal-actions">
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => setModal("")}
              >
                Cancel
              </button>
              <button
                className="btn primary"
                disabled={
                  busy ||
                  !title.trim() ||
                  files.length > 10 ||
                  files.some((f) => f.size > 20 * 1024 * 1024)
                }
              >
                {busy ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <Plus size={16} />
                )}
                Create review
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
      {modal === "glossary" ? (
        <Modal title="Legal field guide" onClose={() => setModal("")}>
          <p className="modal-intro">
            The legal concepts behind the interface. Actual agreement language
            controls the analysis.
          </p>
          <div className="guide-list">
            {glossary.map(([term, meaning, why]) => (
              <section key={term}>
                <h3>{term}</h3>
                <p>{meaning}</p>
                <small>
                  <ArrowRight size={12} />
                  {why}
                </small>
              </section>
            ))}
          </div>
        </Modal>
      ) : null}
      {modal === "architecture" ? (
        <Modal
          title="Decisions behind ClauseTrace"
          onClose={() => setModal("")}
        >
          <p className="modal-intro">
            An inspectable product should have an inspectable architecture. This
            first increment establishes the evidence and review workflow.
          </p>
          <div className="guide-list">
            {decisions.map(([n, title, why, cost]) => (
              <section key={n}>
                <span className="eyebrow">DECISION {n}</span>
                <h3>{title}</h3>
                <p>{why}</p>
                <small>{cost}</small>
              </section>
            ))}
          </div>
        </Modal>
      ) : null}
      {modal === "reviews" ? (
        <Modal title="Your reviews" onClose={() => setModal("")}>
          {bundles.map((b) => (
            <button
              className="all-review"
              key={b.id}
              onClick={() => {
                setId(b.id);
                setView("review");
                setModal("");
              }}
            >
              <FileText size={18} />
              <span>{b.title}</span>
              <ChevronRight size={16} />
            </button>
          ))}
        </Modal>
      ) : null}
    </div>
  );
}

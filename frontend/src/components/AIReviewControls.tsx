import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { api } from "../api";
import type { Bundle } from "../types";

type Capability = { enabled: boolean; reason?: string; model?: string; max_review_usd?: number };
export function AIReviewControls({ bundle, busy, active, onRun }: {
  bundle: Bundle; busy: boolean; active: boolean;
  onRun: (mode: "extractive" | "model") => Promise<void> | void;
}) {
  const [capability, setCapability] = useState<Capability>({ enabled: false });
  const [checking, setChecking] = useState(false);
  async function refresh() {
    setChecking(true);
    try {
      const result = await api<{ ai: Capability }>("/capabilities");
      setCapability(result.ai || { enabled: false, reason: "AI configuration unavailable." });
    } catch {
      setCapability({ enabled: false, reason: "Could not check AI configuration." });
    } finally { setChecking(false); }
  }
  useEffect(() => { void refresh(); }, []);
  const ready = bundle.documents.length > 0 && bundle.documents.every(d => d.status === "ready");
  const attempt = bundle.ai_attempts?.[0];
  const meta = attempt?.metadata;
  const cost = typeof meta?.estimated_cost_usd === "number" ? meta.estimated_cost_usd : null;
  return (
    <section className="ai-controls" aria-label="AI review">
      <div>
        <strong><Sparkles size={16} /> AI termination review</strong>
        <p>AI review sends the supplied document text to OpenAI. Draft conclusions require your review; exact citations are checked automatically.</p>
        {capability.enabled ? (
          <small>{capability.model} · request estimate limited to ${capability.max_review_usd?.toFixed(2)}</small>
        ) : <small>{capability.reason || "Checking AI configuration…"}</small>}
      </div>
      <div className="ai-actions">
        <button className="btn" disabled={checking} onClick={() => void refresh()}>Refresh AI configuration</button>
        <button className="btn primary" disabled={busy || active || !ready || !capability.enabled} onClick={() => void onRun("model")}>
          <Sparkles size={14} /> Run AI review
        </button>
      </div>
      {attempt && meta ? (
        <div className="ai-run-meta" aria-label="Latest AI run">
          <strong>Latest AI attempt: {attempt.state}</strong>
          <span>{cost === null ? "Cost unknown" : "Estimated cost $" + cost.toFixed(4)}</span>
          <span>{typeof meta.input_tokens === "number" ? meta.input_tokens.toLocaleString() + " input tokens" : "Input usage unknown"}</span>
          <span>{typeof meta.output_tokens === "number" ? meta.output_tokens.toLocaleString() + " output tokens" : "Output usage unknown"}</span>
          {typeof meta.elapsed_ms === "number" ? <span>{(meta.elapsed_ms / 1000).toFixed(1)} seconds</span> : null}
          {typeof meta.model === "string" ? <span>{meta.model}</span> : null}
          {typeof meta.prompt_version === "string" ? <span>{meta.prompt_version}</span> : null}
          {attempt.error ? <p>{attempt.error}</p> : null}
        </div>
      ) : null}
    </section>
  );
}

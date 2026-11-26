export type Status =
  | "supported"
  | "contradicted"
  | "insufficient"
  | "unassessed";
export interface Block {
  id: string;
  document_id: string;
  text: string;
  locator: string;
  page: number | null;
  bbox: number[] | null;
}
export interface Document {
  id: string;
  filename: string;
  role: string;
  status: string;
  error: string | null;
  blocks: Block[];
  sha256: string;
}
export interface Citation {
  block_id: string;
  quote: string;
}
export interface Finding {
  id: string;
  category: string;
  title: string;
  summary: string;
  status: Status;
  explanation: string;
  citations: Citation[];
  answerability?: "answerable" | "ambiguous" | "not_found" | "needs_external_facts";
  details?: {
    entitled_party: string | null;
    trigger: string | null;
    notice: string | null;
    cure_period: string | null;
    fees: string | null;
    surviving_obligations: string | null;
  };
}
export interface Review {
  id: string;
  mode: "reference" | "extractive" | "model";
  findings: Finding[];
  created_at: string;
  metadata: Record<string, unknown>;
  elapsed_ms: number;
}
export interface ReviewEvent {
  id: string;
  review_id: string;
  finding_id: string;
  action: "accepted" | "flagged" | "corrected";
  note: string;
  created_at: string;
  actor: string;
}
export interface BundleSummary {
  id: string;
  title: string;
  description: string;
  sample: boolean;
  document_count: number;
}
export interface Bundle extends BundleSummary {
  documents: Document[];
  review: Review | null;
  events: ReviewEvent[];
  review_stale: boolean;
  jobs: { id: string; kind: string; mode?: "extractive" | "model"; state: string; error: string | null }[];
  ai_attempts?: { job_id: string; state: string; metadata: Record<string, unknown>; error: string | null }[];
}
export interface Interval {
  mean: number | null;
  low: number | null;
  high: number | null;
  n: number;
}
export interface CaseScore {
  gold_answerability: string;
  pred_answerability: string | null;
  answerability_exact: boolean;
  outcome: string;
  evidence_recall: number | null;
  evidence_precision: number | null;
  citation_integrity: number | null;
}
export interface EvalRun {
  run_id: string;
  model: string;
  provider: string;
  split: string;
  effort: string | null;
  prompt_version: string | null;
  scorer_version: string | null;
  corpus_version: string | null;
  started_at: string | null;
  cases: number;
  planned_cases: number;
  cost_usd: number | null;
  mean_latency_ms: number | null;
  metrics: Record<string, Interval>;
  outcomes: Record<string, number>;
  stopped: string | null;
  current: boolean;
  replay: boolean;
  scores: Record<string, CaseScore>;
}
export interface EvalCase {
  question: string;
  category: string;
  answerability: string;
  family_id: string;
  expected_answer: string;
  review_status: string | null;
}
export interface EvalOverview {
  runs: EvalRun[];
  cases: Record<string, EvalCase>;
  prompt_version: string;
  scorer_version: string;
  corpus_version: string | null;
  labels: string;
}

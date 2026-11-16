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

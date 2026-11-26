import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, beforeEach } from "vitest";
import { Evals } from "./Evals";
import { api } from "../api";
import type { EvalOverview, EvalRun } from "../types";

vi.mock("../api", () => ({ api: vi.fn() }));

const ci = (mean: number) => ({ mean, low: mean - 0.1, high: Math.min(1, mean + 0.05), n: 2 });
const score = (pred: string, gold = "answerable") => ({
  gold_answerability: gold, pred_answerability: pred, answerability_exact: pred === gold,
  outcome: "attempted", evidence_recall: 0.4, evidence_precision: 1, citation_integrity: 1,
});
const run = (model: string, cost: number, scores: EvalRun["scores"], current = true): EvalRun => ({
  run_id: `run-${model}`, model, provider: "anthropic", split: "dev", effort: "low",
  prompt_version: "termination-qa-v2", scorer_version: "deterministic-v2", corpus_version: "v1",
  started_at: "2026-11-19T05:00:00Z", cases: 2, planned_cases: 2, cost_usd: cost, mean_latency_ms: 2900,
  metrics: { answerability_accuracy: ci(cost > 1 ? 1 : 0.5) }, outcomes: {}, stopped: null, current, replay: false, scores,
});
const overview: EvalOverview = {
  prompt_version: "termination-qa-v2", scorer_version: "deterministic-v2", corpus_version: "termination-corpus-v2", labels: "draft",
  cases: {
    q1: { question: "Who may terminate?", category: "convenience", answerability: "answerable", family_id: "f", expected_answer: "Either party.", review_status: "human_reviewed" },
    q2: { question: "Is a cure period stated?", category: "cure", answerability: "answerable", family_id: "f", expected_answer: "Yes.", review_status: "agent_reviewed_draft" },
  },
  runs: [
    run("claude-opus-5-5", 1.75, { q1: score("answerable"), q2: score("answerable") }),
    run("claude-haiku-5-5", 0.04, { q1: score("answerable"), q2: score("not_found") }),
    run("claude-sonnet-5-5", 0.83, {}, false),
  ],
};

beforeEach(() => { vi.mocked(api).mockReset(); });

it("compares current runs cheapest first and lists only missed questions by default", async () => {
  vi.mocked(api).mockResolvedValue(overview);
  const user = userEvent.setup();
  render(<Evals />);
  const table = (await screen.findByRole("heading", { name: "Model comparison" })).closest("section")!;
  const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  expect(headers.slice(1)).toEqual(["Haikulow effort", "Opuslow effort"]);
  expect(screen.getByText("Is a cure period stated?")).toBeInTheDocument();
  expect(screen.queryByText("Who may terminate?")).not.toBeInTheDocument();
  expect(screen.getByText("not found")).toBeInTheDocument();

  await user.click(screen.getByLabelText("Only questions a model got wrong"));
  expect(screen.getByText("Who may terminate?")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /Is a cure period stated/ }));
  expect(screen.getByText("Yes.")).toBeInTheDocument();
  expect(screen.getAllByText("compared")).toHaveLength(2);
  expect(screen.getByText(/1 of 2 of these labels are confirmed by one human reviewer/)).toBeInTheDocument();
  expect(screen.getAllByText("human reviewed")).toHaveLength(1);
});

it("shows the API error", async () => {
  vi.mocked(api).mockImplementation(() => Promise.reject(new Error("Request failed (500)")));
  render(<Evals />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Request failed (500)");
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, beforeEach } from "vitest";
import { AIReviewControls } from "./AIReviewControls";
import { api } from "../api";
import type { Bundle } from "../types";
vi.mock("../api", () => ({ api: vi.fn() }));
const bundle = { documents: [{ status: "ready" }], ai_attempts: [], review: null } as unknown as Bundle;
beforeEach(() => vi.mocked(api).mockReset());
it("disables live calls and explains missing configuration", async () => {
  vi.mocked(api).mockResolvedValue({ ai: { enabled: false, reason: "Set OPENAI_API_KEY locally." } });
  render(<AIReviewControls bundle={bundle} busy={false} active={false} onRun={vi.fn()} />);
  expect(await screen.findByText("Set OPENAI_API_KEY locally.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Run AI review" })).toBeDisabled();
});
it("starts model mode explicitly and discloses the external provider", async () => {
  const run = vi.fn();
  vi.mocked(api).mockResolvedValue({ ai: { enabled: true, model: "test-model", max_review_usd: .25 } });
  render(<AIReviewControls bundle={bundle} busy={false} active={false} onRun={run} />);
  await screen.findByText(/test-model/);
  expect(screen.getByText(/sends the supplied document text to OpenAI/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Run AI review" }));
  expect(run).toHaveBeenCalledWith("model");
});
it("does not display unknown failed-call cost as zero", async () => {
  vi.mocked(api).mockResolvedValue({ ai: { enabled: false, reason: "Unavailable" } });
  const failed = { ...bundle, ai_attempts: [{ job_id: "j", state: "failed", metadata: { estimated_cost_usd: null, input_tokens: null, output_tokens: null }, error: "Connection failed" }] };
  render(<AIReviewControls bundle={failed as Bundle} busy={false} active={false} onRun={vi.fn()} />);
  await screen.findByText("Unavailable");
  expect(screen.getByText(/Cost unknown/)).toBeVisible();
});

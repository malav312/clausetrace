import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { Findings } from "./Findings";
import type { Finding } from "../types";
const findings: Finding[] = [
  {
    id: "one",
    category: "Notice",
    title: "Thirty days notice",
    summary: "For Customer only.",
    status: "supported",
    explanation: "Amended.",
    citations: [{ block_id: "doc:1", quote: "Thirty days" }],
  },
  {
    id: "two",
    category: "Fees",
    title: "No fee is contradicted",
    summary: "Two months fee.",
    status: "contradicted",
    explanation: "Fee remains.",
    citations: [],
  },
];
it("filters findings by evidence status without changing the underlying list", async () => {
  const user = userEvent.setup();
  render(
    <Findings
      findings={findings}
      selected="one"
      events={[]}
      onSelect={() => {}}
      onCite={() => {}}
    />,
  );
  await user.click(screen.getByRole("button", { name: /Needs attention/ }));
  expect(screen.queryByText("Thirty days notice")).not.toBeInTheDocument();
  expect(screen.getByText("No fee is contradicted")).toBeVisible();
  await user.click(screen.getByRole("button", { name: /All findings/ }));
  expect(screen.getByText("Thirty days notice")).toBeVisible();
});
it("passes the precise source block when a citation is clicked", async () => {
  const user = userEvent.setup();
  const cite = vi.fn();
  render(
    <Findings
      findings={findings}
      selected="one"
      events={[]}
      onSelect={() => {}}
      onCite={cite}
    />,
  );
  await user.click(screen.getByRole("button", { name: /Source 1/ }));
  expect(cite).toHaveBeenCalledWith("doc:1", "one");
});
it("shows reviewer decision separately from evidence classification", () => {
  render(
    <Findings
      findings={findings}
      selected="one"
      events={[
        {
          id: "event",
          review_id: "r",
          finding_id: "one",
          action: "flagged",
          note: "Check date",
          created_at: "2026-01-01",
          actor: "Local reviewer",
        },
      ]}
      onSelect={() => {}}
      onCite={() => {}}
    />,
  );
  expect(screen.getByText("Flagged by reviewer")).toBeVisible();
  expect(screen.getByText("Supported")).toBeVisible();
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { Evidence } from "./Evidence";
import type { Bundle, Finding } from "../types";
const finding: Finding = {
  id: "f",
  category: "Notice",
  title: "Notice period",
  summary: "Review it",
  status: "unassessed",
  explanation: "Read the clause.",
  citations: [{ block_id: "b", quote: "Thirty days notice." }],
};
const bundle: Bundle = {
  id: "bundle",
  title: "Test",
  description: "",
  sample: false,
  document_count: 1,
  review_stale: false,
  jobs: [],
  events: [],
  review: {
    id: "r",
    mode: "extractive",
    findings: [finding],
    created_at: "2026-01-01",
    metadata: {},
    elapsed_ms: 1,
  },
  documents: [
    {
      id: "d",
      filename: "contract.html",
      role: "agreement",
      status: "ready",
      error: null,
      sha256: "hash",
      blocks: [
        {
          id: "b",
          document_id: "d",
          text: "Thirty days notice.",
          locator: "Paragraph 1",
          page: null,
          bbox: null,
        },
      ],
    },
  ],
};
it("requires a correction and submits the reviewer text separately", async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue(undefined);
  render(
    <Evidence
      bundle={bundle}
      finding={finding}
      blockId="b"
      onBlock={() => {}}
      onDecision={save}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Correct" }));
  expect(
    screen.getByRole("button", { name: "Save correction" }),
  ).toBeDisabled();
  await user.type(
    screen.getByLabelText("Your correction"),
    "Applies to Customer only.",
  );
  await user.click(screen.getByRole("button", { name: "Save correction" }));
  expect(save).toHaveBeenCalledWith("corrected", "Applies to Customer only.");
  expect(screen.getByText("Thirty days notice.")).toBeVisible();
});
it("keeps API failure visible and does not pretend a decision was saved", async () => {
  const user = userEvent.setup();
  render(
    <Evidence
      bundle={bundle}
      finding={finding}
      blockId="b"
      onBlock={() => {}}
      onDecision={async () => {
        throw new Error("The review changed.");
      }}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Accept" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The review changed.",
  );
  expect(screen.queryByText("Accepted")).not.toBeInTheDocument();
});

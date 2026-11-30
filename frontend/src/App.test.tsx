import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi, beforeEach } from "vitest";
import App from "./App";
import { api } from "./api";
import type { Bundle } from "./types";
vi.mock("./api", () => ({
  api: vi.fn(),
  json: (body: unknown) => ({ method: "POST", body: JSON.stringify(body) }),
}));
const base: Bundle = {
  id: "sample-northstar",
  title: "Upload test",
  description: "",
  sample: false,
  document_count: 0,
  documents: [],
  review: null,
  review_stale: false,
  events: [],
  jobs: [],
};
beforeEach(() => vi.mocked(api).mockReset());
it("keeps the failed filename visible after refreshing a partly accepted batch", async () => {
  const user = userEvent.setup();
  let count = 0;
  vi.mocked(api).mockImplementation(async (path, init) => {
    if (path === "/bundles") return [base];
    if (init?.method === "POST") {
      count++;
      if (count === 2) throw new Error("File is too large.");
      return { id: "doc" };
    }
    return base;
  });
  render(<App />);
  await screen.findByRole("heading", { name: "Upload test" });
  await user.click(screen.getByRole("button", { name: "Sources" }));
  await user.upload(screen.getByLabelText("Add documents"), [
    new File(["<p>ok</p>"], "accepted.html", { type: "text/html" }),
    new File(["<p>bad</p>"], "rejected.html", { type: "text/html" }),
  ]);
  expect(await screen.findByRole("alert")).toHaveTextContent("rejected.html");
  expect(screen.getByRole("alert")).toHaveTextContent("File is too large.");
});
it("shows terminal review failures instead of silently returning to the old report", async () => {
  const failed = {
    ...base,
    jobs: [
      {
        id: "job",
        kind: "review",
        state: "failed",
        error: "Worker lease expired after three attempts.",
      },
    ],
  };
  vi.mocked(api).mockImplementation(async (path) =>
    path === "/bundles" ? [base] : failed,
  );
  render(<App />);
  await screen.findByRole("heading", { name: "Upload test" });
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Worker lease expired",
  );
  expect(
    screen.getByRole("button", { name: "Retry extraction" }),
  ).toBeVisible();
});
it("navigates to source documents from the header", async () => {
  const user = userEvent.setup();
  vi.mocked(api).mockImplementation(async (path) =>
    path === "/bundles" ? [base] : base,
  );
  render(<App />);
  await screen.findByRole("heading", { name: "Upload test" });
  await user.click(
    within(screen.getByRole("navigation", { name: "Main navigation" })).getByRole("button", { name: "Sources" }),
  );
  expect(
    screen.getByRole("heading", { name: "Source library", level: 1 }),
  ).toBeVisible();
});

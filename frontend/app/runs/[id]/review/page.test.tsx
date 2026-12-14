import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import Review from "./page";
import type { Proposal, Run } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  download: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useParams: () => ({ id: "old-run" }), useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: React.ComponentProps<"a">) => <a href={href} {...props}>{children}</a>,
}));
vi.mock("@/lib/api", () => ({
  api: mocks.api,
  json: (data: unknown) => ({ method: "POST", body: JSON.stringify(data) }),
}));
vi.mock("@/lib/download", () => ({ download: mocks.download }));

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
});

test("a superseded proposal is historical, links to its replacement, and has no decision or contract controls", async () => {
  const proposal: Proposal = {
    status: "superseded",
    approved: false,
    version: "1",
    valid_until: "2027-01-31",
    required_acknowledgements: ["risk_warnings"],
    document: "# Historical proposal\nHistorical document content.",
    lineage_id: "lineage-1",
  };
  const run: Run = {
    id: "old-run",
    status: "superseded",
    steps: [],
    error: null,
    approval_status: "superseded",
    result: null,
    lineage_id: "lineage-1",
    lineage_history: [
      {
        id: "old-run",
        lineage_sequence: 1,
        created_at: "2026-12-10T10:00:00Z",
        status: "superseded",
        approval_status: "superseded",
        proposal_version: "1",
        parent_run_id: null,
        supersedes_run_id: null,
      },
      {
        id: "new-run",
        lineage_sequence: 2,
        created_at: "2026-12-11T10:00:00Z",
        status: "awaiting_approval",
        approval_status: "awaiting_approval",
        proposal_version: "2",
        parent_run_id: "old-run",
        supersedes_run_id: "old-run",
      },
    ],
  };
  mocks.api.mockImplementation((path: string) => {
    if (path === "/runs/old-run/proposal") return Promise.resolve(proposal);
    if (path === "/runs/old-run") return Promise.resolve(run);
    return Promise.reject(new Error("Unexpected API request"));
  });

  render(<Review />);

  expect(await screen.findByRole("heading", { name: "This proposal was superseded" })).toBeTruthy();
  expect(screen.getByText(/A newer proposal version replaced this one/)).toBeTruthy();
  expect(screen.getByText(/it is not itself an owner decision/)).toBeTruthy();
  expect(screen.getByText("Historical document content.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "View newer version 2" }).getAttribute("href")).toBe("/runs/new-run/review");

  fireEvent.click(screen.getByRole("button", { name: "Download" }));
  expect(mocks.download).toHaveBeenCalledWith(proposal.document, "proposal-v1.md");

  expect(screen.queryByRole("button", { name: "Approve proposal" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Request changes" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Reject" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Continue to the contract" })).toBeNull();
  expect(screen.queryByText("Decision recorded")).toBeNull();
});

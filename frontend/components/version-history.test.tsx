import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { LineageEntry } from "@/lib/api";
import { VersionHistory } from "./version-history";

const history: LineageEntry[] = [
  {
    id: "previous-version",
    lineage_sequence: 1,
    created_at: "2026-12-10T10:00:00Z",
    status: "approved",
    approval_status: "superseded",
    proposal_version: "1",
    parent_run_id: null,
    supersedes_run_id: null,
  },
  {
    id: "current-version",
    lineage_sequence: 2,
    created_at: "2026-12-11T10:00:00Z",
    status: "awaiting_approval",
    approval_status: "awaiting_approval",
    proposal_version: "2",
    parent_run_id: "previous-version",
    supersedes_run_id: "previous-version",
  },
];

test("version history exposes status, lineage links, and the current page accessibly", () => {
  render(<VersionHistory history={[...history].reverse()} currentRunId="current-version" />);

  const list = screen.getByRole("list", { name: "Proposal version history" });
  expect(list.querySelectorAll("li")).toHaveLength(2);
  expect(list.querySelector("li")?.textContent).toContain("Version 1");
  expect(screen.getByText("Superseded")).toBeTruthy();
  expect(screen.getByText("Replaces run previous")).toBeTruthy();
  expect(screen.getByRole("link", { name: /open this run, run current-/i }).getAttribute("aria-current")).toBe("true");
  expect(screen.getByRole("link", { name: /open this version, run previous$/i })).toBeTruthy();
});

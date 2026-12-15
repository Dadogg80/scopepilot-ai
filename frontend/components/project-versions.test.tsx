import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { ProjectVersions } from "./project-versions";
import { historyStatus, otherProjectSeries } from "@/lib/project-navigation";
import type { LineageEntry, RunSummary } from "@/lib/api";

afterEach(cleanup);
const first: LineageEntry = {
  id: "previous-version", created_at: "2026-12-10T10:00:00Z", lineage_sequence: 1,
  status: "blocked", approval_status: null, proposal_version: null,
  parent_run_id: null, supersedes_run_id: null,
};
const revision: LineageEntry = {
  ...first, id: "revised-version", created_at: "2026-12-11T10:00:00Z", lineage_sequence: 2,
  status: "awaiting_approval", approval_status: "awaiting_approval", proposal_version: "1",
  parent_run_id: first.id,
};

test("shows recent versions as compact links, with latest first and replaced status", () => {
  render(<ProjectVersions history={[first, revision]} selectedId={revision.id} />);
  const list = within(screen.getByRole("region", { name: "Run versions" })).getAllByRole("link");
  expect(list.map((link) => link.getAttribute("href"))).toEqual([
    "/runs/revised-version/history", "/runs/revised-version", "/runs/previous-version",
  ]);
  expect(list[1].getAttribute("aria-current")).toBe("page");
  expect(list[1].textContent).toContain("Latest");
  expect(list[2].textContent).toContain("Replaced");
});

test("a failed or queued replacement cannot close its parent or change an approved decision", () => {
  for (const status of ["queued", "running", "failed", "blocked"]) {
    expect(historyStatus(first, [first, { ...revision, status, approval_status: null }])).toBe("blocked");
  }
  const pending = { ...first, status: "awaiting_approval", approval_status: "awaiting_approval" };
  expect(historyStatus(pending, [pending, { ...revision, status: "failed", approval_status: null }]))
    .toBe("awaiting_approval");
  expect(historyStatus({ ...pending, approval_status: "superseded" }, [pending, revision])).toBe("superseded");
  expect(historyStatus({ ...first, approval_status: "approved" }, [first, revision])).toBe("approved");
});


test("older independently started runs are reachable without changing their status or lineage", () => {
  const base = { id: "current", lineage_id: "series-one", customer_name: "Fictional", project_name: "Same project",
    total_price: null, currency: null, status: "awaiting_approval", created_at: "2026-12-13T10:00:00Z" };
  const old = { ...base, id: "another-series", lineage_id: "series-two", approval_status: "approved", status: "approved",
    created_at: "2026-12-10T10:00:00Z" };
  const others = otherProjectSeries(base, [base, old, {...old, id:"hidden", visibility:"trash"}] as RunSummary[]);
  expect(others).toEqual([old]);
  render(<ProjectVersions history={[revision]} selectedId="current" otherRuns={others} />);
  const link = screen.getByRole("link", { name: /Run another-.*Approved/ });
  expect(link.getAttribute("href")).toBe("/runs/another-series");
});

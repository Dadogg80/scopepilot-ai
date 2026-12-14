import { expect, test } from "vitest";
import type { RunSummary } from "@/lib/api";
import { amounts, attention, currentProposals, currentRuns, projectRuns, funnel, marginHealth } from "@/lib/dashboard";

const run = (id: string, status: string, extra: Partial<RunSummary> = {}): RunSummary => ({
  id, status, created_at: "2026-12-13T10:00:00", customer_name: id, project_name: "P",
  total_price: null, currency: null, ...extra,
});

test("runs that need the owner come first, a decision before a stopped run", () => {
  const items = attention([
    run("a", "approved"),
    run("b", "failed"),
    run("c", "awaiting_approval", { open_questions: 2 }),
    run("d", "needs_revision"),
  ]);

  expect(items.map((i) => [i.run.id, i.action, i.href])).toEqual([
    ["c", "Review proposal", "/runs/c/review"],
    ["b", "See why it stopped", "/runs/b"],
    ["d", "Rework the proposal", "/runs/d"],
  ]);
  expect(items[0].detail).toBe("2 open questions");
});

test("the funnel and the margin bands count what each run reached", () => {
  const runs = [
    run("a", "approved", { total_price: "1000", currency: "EUR", margin_status: "green" }),
    run("b", "awaiting_approval", { total_price: "500.4", currency: "EUR", margin_status: "red" }),
    run("c", "awaiting_approval", { total_price: "2000", currency: "NOK", margin_status: "yellow" }),
    run("d", "blocked"),
  ];

  expect(funnel(runs).map((s) => [s.label, s.count, s.value])).toEqual([
    ["Current runs", 4, ""],
    ["Proposals drafted", 3, "EUR 1,500 · NOK 2,000"],
    ["Approved", 1, "EUR 1,000"],
  ]);
  expect(marginHealth(runs)).toEqual({ green: 1, yellow: 1, red: 1 });
  expect(amounts([run("e", "blocked")])).toBe("–");
});

test("current-work counters collapse rerun history and honor explicit superseded status", () => {
  const runs = [
    run("a-v1", "approved", {
      created_at: "2026-12-10T10:00:00Z", lineage_id: "a", approval_status: "superseded",
      proposal_version: "1", total_price: "900", currency: "EUR", margin_status: "green",
    }),
    run("a-v2", "awaiting_approval", {
      created_at: "2026-12-11T10:00:00Z", lineage_id: "a", approval_status: "awaiting_approval",
      proposal_version: "2", supersedes_run_id: "a-v1", total_price: "1000", currency: "EUR", margin_status: "yellow",
    }),
    run("b-v1", "awaiting_approval", {
      created_at: "2026-12-10T10:00:00Z", lineage_id: "b", approval_status: "awaiting_approval",
      proposal_version: "1", total_price: "700", currency: "NOK",
    }),
    run("b-retry", "failed", {
      created_at: "2026-12-12T10:00:00Z", lineage_id: "b", parent_run_id: "b-v1",
    }),
  ];

  expect(currentRuns(runs).map((item) => item.id)).toEqual(["b-retry", "a-v2"]);
  expect(currentProposals(runs).map((item) => item.id)).toEqual(["a-v2", "b-v1"]);
  expect(funnel(runs)).toEqual([
    { label: "Current runs", count: 2, value: "" },
    { label: "Proposals drafted", count: 2, value: "EUR 1,000 · NOK 700" },
    { label: "Approved", count: 0, value: "–" },
  ]);
  expect(marginHealth(runs)).toEqual({ green: 0, yellow: 1, red: 0 });
});

test("proposal counters honor explicit status without replacing dashboard execution status", () => {
  const old = run("old", "approved", { approval_status: "superseded", lineage_id: "lineage" });
  const pending = run("new", "running", { approval_status: "awaiting_approval", lineage_id: "lineage-2" });
  expect(currentProposals([old, pending]).map((item) => item.id)).toEqual(["new"]);
  expect(attention([old, pending])).toEqual([]);
});

test("project cards combine named runs across lineages and keep different customers separate", () => {
  const first = run("a", "approved", { customer_name: "Example" });
  const second = run("b", "failed", { customer_name: " example ", created_at: "2026-12-14T10:00:00" });
  const other = run("c", "blocked");
  expect(projectRuns([first, second, other])).toEqual([[second, first], [other]]);
});

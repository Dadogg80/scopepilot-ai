import { expect, test } from "vitest";
import type { RunSummary } from "@/lib/api";
import { amounts, attention, funnel, marginHealth } from "@/lib/dashboard";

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
    ["Runs started", 4, ""],
    ["Proposals drafted", 3, "EUR 1,500 · NOK 2,000"],
    ["Approved", 1, "EUR 1,000"],
  ]);
  expect(marginHealth(runs)).toEqual({ green: 1, yellow: 1, red: 1 });
  expect(amounts([run("e", "blocked")])).toBe("–");
});

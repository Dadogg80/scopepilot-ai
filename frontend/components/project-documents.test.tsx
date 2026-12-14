import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { ProjectDocumentLinks } from "./dashboard";
import type { RunSummary } from "@/lib/api";

afterEach(cleanup);

const row = (id: string, status: string, extra: Partial<RunSummary> = {}): RunSummary => ({
  id, status, created_at: id === "new" ? "2026-12-14T20:00:00Z" : "2026-12-14T19:00:00Z",
  customer_name: "Test customer", project_name: "Test project", total_price: null, currency: null, ...extra,
});

test("a newer blocked run does not hide the project's approved proposal or saved contract", () => {
  render(<ProjectDocumentLinks runs={[
    row("new", "blocked"), row("old", "approved", { approval_status: "approved", proposal_version: "1", has_contract_draft: true }),
  ]} />);
  expect(screen.getByRole("link", { name: "Open proposal v1" }).getAttribute("href")).toBe("/runs/old/review");
  expect(screen.getByRole("link", { name: "Open contract draft v1" }).getAttribute("href")).toBe("/runs/old/contract");
});

test("a pending proposal has a review link but does not advertise an unsaved contract", () => {
  render(<ProjectDocumentLinks runs={[row("new", "awaiting_approval")]} />);
  expect(screen.getByRole("link", { name: "Review proposal" }).getAttribute("href")).toBe("/runs/new/review");
  expect(screen.queryByRole("link", { name: /contract/i })).toBeNull();
});

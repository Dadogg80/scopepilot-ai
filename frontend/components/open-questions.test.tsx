import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { Run } from "@/lib/api";
import { OpenQuestions } from "./open-questions";

afterEach(cleanup);

function makeRun(): Run {
  return {
    id: "run-current",
    status: "blocked",
    transcript: "Original meeting transcript",
    steps: [],
    error: null,
    approval_status: null,
    lineage_history: [{ id: "run-1", lineage_sequence: 1, created_at: "", status: "blocked", approval_status: null, proposal_version: "1", parent_run_id: null, supersedes_run_id: null }],
    clarification_progress: {
      round: 1,
      new_questions: 1,
      repeated_questions: 1,
      resolved_questions: 1,
      unresolved_material: 1,
      stalled_rounds: 0,
      stalled: false,
      escalate_to_owner: false,
      meaningful_progress: true,
    },
    clarifications: [
      {
        id: "CL-BUDGET",
        question: "What is the approved budget?",
        category: "budget",
        priority: "important",
        materiality: "non_critical",
        status: "open",
        originating_agent: "Scope & Requirements",
        originating_run_id: "run-current",
        created_at: "2026-12-13T00:00:00Z",
        introduced_in_revision: 1,
        new_reason: "Still absent after review of the original meeting.",
      },
      {
        id: "CL-SCOPE",
        question: "Which authentication method is required?",
        category: "scope",
        priority: "blocking",
        materiality: "material",
        status: "reopened",
        reopening_justification: "The customer answer conflicts with the earlier decision.",
        originating_agent: "Meeting Intelligence",
        originating_run_id: "run-1",
        created_at: "2026-12-12T00:00:00Z",
      },
      {
        id: "CL-RESOLVED",
        question: "Are external integrations required?",
        category: "integration",
        priority: "optional",
        materiality: "non_critical",
        status: "resolved",
        customer_answer: "No external integrations.",
        answer_history: [{ answer: "No external integrations.", run_id: "run-1", created_at: "2026-12-13T00:00:00Z" }],
        resolution_reason: "The customer confirmed none are needed.",
        events: [{
          kind: "resolved",
          agent: "Scope & Requirements",
          run_id: "run-1",
          revision: 1,
          at: "2026-12-13T00:00:00Z",
          reason: "The customer confirmed none are needed.",
        }],
        originating_agent: "Scope & Requirements",
        originating_run_id: "run-1",
        created_at: "2026-12-12T00:00:00Z",
      },
    ],
    result: {
      scope_requirements: {
        project_overview: "Synthetic project",
        functional_requirements: [],
        out_of_scope: [],
        assumptions: [{ id: "AS-1", text: "No external integration is assumed.", requires_approval: true }],
      },
    },
  };
}

test("shows clarification status, priority, revision progress, assumptions and historical answers", () => {
  render(<OpenQuestions run={makeRun()} onRerun={vi.fn(async () => {})} />);

  expect(screen.getByText(/Revision 1 · 2 open · 1 blocking · 1 non-blocking/)).toBeTruthy();
  expect(screen.getByText("New this revision")).toBeTruthy();
  expect(screen.getByText(/Why it was raised:/)).toBeTruthy();
  expect(screen.getByText("No external integration is assumed. — owner approval required")).toBeTruthy();
  expect(screen.getByText(/Answered, resolved and deferred history/)).toBeTruthy();
  expect(screen.getByText("No external integrations.")).toBeTruthy();
  expect(screen.getByText("Lifecycle events (1)")).toBeTruthy();
});

test("submits all non-empty answers in one revision without altering the transcript", async () => {
  const onRerun = vi.fn(async () => {});
  const run = makeRun();
  render(<OpenQuestions run={run} onRerun={onRerun} />);

  fireEvent.change(screen.getByLabelText("What is the approved budget?"), { target: { value: "TBD" } });
  fireEvent.change(screen.getByLabelText("Which authentication method is required?"), { target: { value: "Passkey" } });
  fireEvent.click(screen.getAllByLabelText("I confirm the customer has fully answered this question.")[0]);
  fireEvent.click(screen.getByRole("button", { name: "Submit 2 answers, 0 reopenings, and 0 deferrals and revise" }));

  await waitFor(() => expect(onRerun).toHaveBeenCalledWith([
    { clarification_id: "CL-BUDGET", answer: "TBD", complete: true },
    { clarification_id: "CL-SCOPE", answer: "Passkey", complete: false },
  ], [], []));
  expect(run.transcript).toBe("Original meeting transcript");
});

test("editing an answer after confirmation clears explicit completeness", async () => {
  const onRerun = vi.fn(async () => {});
  render(<OpenQuestions run={makeRun()} onRerun={onRerun} />);

  const answer = screen.getByLabelText("What is the approved budget?");
  const complete = screen.getAllByLabelText(
    "I confirm the customer has fully answered this question.",
  )[0] as HTMLInputElement;
  fireEvent.change(answer, { target: { value: "Approved budget confirmed" } });
  fireEvent.click(complete);
  expect(complete.checked).toBe(true);

  fireEvent.change(answer, { target: { value: "Updated budget answer" } });
  expect(complete.checked).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Submit 1 answer, 0 reopenings, and 0 deferrals and revise" }));

  await waitFor(() => expect(onRerun).toHaveBeenCalledWith([
    { clarification_id: "CL-BUDGET", answer: "Updated budget answer", complete: false },
  ], [], []));
});

test("reopening a resolved clarification requires a reason and new evidence", async () => {
  const onRerun = vi.fn(async () => {});
  render(<OpenQuestions run={makeRun()} onRerun={onRerun} />);

  fireEvent.click(screen.getByLabelText("Reopen this clarification for new evidence or a changed assessment"));
  fireEvent.change(screen.getByLabelText("Why should it be reopened?"), { target: { value: "The customer changed the integration decision." } });
  fireEvent.change(screen.getByLabelText("New evidence (required unless the blocking assessment changes)"), { target: { value: "Customer email confirms a new billing system." } });
  fireEvent.click(screen.getByRole("button", { name: "Submit 0 answers, 1 reopening, and 0 deferrals and revise" }));

  await waitFor(() => expect(onRerun).toHaveBeenCalledWith([], [{
    clarification_id: "CL-RESOLVED",
    reason: "The customer changed the integration decision.",
    evidence: "Customer email confirms a new billing system.",
  }], []));
});

test("deferral requires an owner reason and is submitted separately from an answer", async () => {
  const onRerun = vi.fn(async () => {});
  render(<OpenQuestions run={makeRun()} onRerun={onRerun} />);

  fireEvent.click(screen.getAllByLabelText("Defer this question with a reason (it remains unresolved)")[0]);
  fireEvent.change(screen.getAllByLabelText("Deferral reason")[0], { target: { value: "Awaiting the customer's budget decision." } });
  fireEvent.click(screen.getByRole("button", { name: "Submit 0 answers, 0 reopenings, and 1 deferral and revise" }));

  await waitFor(() => expect(onRerun).toHaveBeenCalledWith([], [], [{
    clarification_id: "CL-BUDGET",
    reason: "Awaiting the customer's budget decision.",
  }]));
});

test("a stalled clarification cycle is escalated without offering approval", () => {
  const run = makeRun();
  run.clarification_progress = { ...run.clarification_progress!, stalled: true, stalled_rounds: 2, escalate_to_owner: true };
  render(<OpenQuestions run={run} onRerun={vi.fn(async () => {})} />);

  expect(screen.getByText(/Clarification has stalled/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /approve/i })).toBeNull();
});

import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { BlockedPanel } from "./blocked";
import type { Run } from "@/lib/api";

const transcript = "The key is denied; the second key is denied.";
const deniedOffsets = [transcript.indexOf("denied"), transcript.lastIndexOf("denied")];
const scrollIntoViewDescriptor = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollIntoView");

afterEach(() => {
  cleanup();
  if (scrollIntoViewDescriptor) {
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", scrollIntoViewDescriptor);
  } else {
    Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
  }
});

function makeRun(overrides: Partial<Run> = {}): Run {
  return {
    id: "run-1",
    status: "blocked",
    transcript,
    steps: [],
    error: null,
    approval_status: null,
    result: { blocking_reasons: ["Proposal: the transcript needs review"] },
    ...overrides,
  };
}

function runWithLocations(): Run {
  return makeRun({
    result: {
      blocking_reasons: ["Proposal: the transcript needs review"],
      blocking_issues: [{
        code: "REVIEW",
        source: "Proposal",
        message: "Review this exact reported occurrence.",
        occurrences: deniedOffsets.map((start_utf16) => ({
          start_utf16,
          end_utf16: start_utf16 + "denied".length,
          text: "denied",
        })),
      }],
    },
  });
}

test("legacy blocker reasons are not treated as transcript locations, and internal errors are not exposed", () => {
  const { container } = render(
    <BlockedPanel
      run={makeRun({ status: "failed", error: "Sensitive raw exception details" })}
      onRetry={vi.fn(async () => {})}
    />,
  );

  expect(screen.getByText("Proposal:")).toBeTruthy();
  expect(screen.getByText(/No validated transcript location was supplied/)).toBeTruthy();
  expect(screen.getByText(/An internal processing error prevented this run/)).toBeTruthy();
  expect(container.textContent).not.toContain("Sensitive raw exception details");
  expect(screen.queryByRole("button", { name: "Replace this occurrence" })).toBeNull();
  expect(container.querySelector("mark")).toBeNull();
});

test("shows a resource capacity blocker with its own source and details", () => {
  const reason = "Developer (dev-1): 44 h planned 2027-01-25 to 2027-01-29, only 37.50 h free; overbooked by 6.50 h";
  render(<BlockedPanel run={makeRun({ result: { blocking_reasons: [`Resource Planning: ${reason}`] } })}
    onRetry={vi.fn(async () => {})} />);
  expect(screen.getByText("Resource Planning:")).toBeTruthy();
  expect(screen.getByText(reason)).toBeTruthy();
  expect(screen.getByText(/Review the capacity conflict/)).toBeTruthy();
});

test("keeps the full transcript editor and rerun available when locations are missing", async () => {
  const onRetry = vi.fn(async () => {});
  const run = makeRun();
  render(<BlockedPanel run={run} onRetry={onRetry} />);
  const editor = screen.getByRole("textbox", { name: "Transcript" }) as HTMLTextAreaElement;

  expect(editor.value).toBe(transcript);
  fireEvent.change(editor, { target: { value: "A user-edited transcript." } });
  expect(run.transcript).toBe(transcript);
  expect((screen.getByRole("button", { name: "Run again with my changes" }) as HTMLButtonElement).disabled).toBe(false);

  fireEvent.click(screen.getByRole("button", { name: "Run again with my changes" }));
  await waitFor(() => expect(onRetry).toHaveBeenCalledWith("A user-edited transcript."));
});

test("navigates through every validated occurrence and highlights the selected one", () => {
  render(<BlockedPanel run={runWithLocations()} onRetry={vi.fn(async () => {})} />);

  expect(screen.getByText("Occurrence 1 of 2")).toBeTruthy();
  expect(screen.getByText(/Possible transcript match only/)).toBeTruthy();
  expect(screen.getByText(/does not prove that the matched text caused the block/)).toBeTruthy();
  expect(document.querySelectorAll("mark")).toHaveLength(2);
  expect(document.querySelector('mark[aria-current="true"]')?.textContent).toBe("denied");

  fireEvent.click(screen.getByRole("button", { name: "Next occurrence" }));

  expect(screen.getByText("Occurrence 2 of 2")).toBeTruthy();
  expect(document.querySelectorAll('mark[aria-current="true"]')).toHaveLength(1);
});

test("scrolls to and focuses the first, next, and previous selected occurrence", async () => {
  const scroll = vi.fn();
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", { configurable: true, value: scroll });
  render(<BlockedPanel run={runWithLocations()} onRetry={vi.fn(async () => {})} />);

  await waitFor(() => {
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Reported transcript occurrence 1 of 2");
  });
  expect(scroll).toHaveBeenLastCalledWith({ behavior: "auto", block: "center", inline: "nearest" });

  fireEvent.click(screen.getByRole("button", { name: "Next occurrence" }));
  await waitFor(() => {
    expect(scroll).toHaveBeenCalledTimes(2);
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Reported transcript occurrence 2 of 2");
  });

  fireEvent.click(screen.getByRole("button", { name: "Previous occurrence" }));
  await waitFor(() => {
    expect(scroll).toHaveBeenCalledTimes(3);
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Reported transcript occurrence 1 of 2");
  });
});

test("replaces only after explicit confirmation and reruns with the edited transcript", async () => {
  const onRetry = vi.fn(async () => {});
  const run = runWithLocations();
  render(<BlockedPanel run={run} onRetry={onRetry} />);
  const replacement = screen.getByRole("textbox", { name: "Replacement for occurrence 1" });

  fireEvent.change(replacement, { target: { value: "reviewed" } });
  expect(document.querySelectorAll("mark")[0].textContent).toBe("denied");
  expect((screen.getByRole("button", { name: "Run again with my changes" }) as HTMLButtonElement).disabled).toBe(true);

  fireEvent.click(screen.getByRole("button", { name: "Replace this occurrence" }));
  expect(document.querySelectorAll("mark")[0].textContent).toBe("reviewed");
  expect(screen.getByText("This occurrence was replaced in your draft.")).toBeTruthy();
  expect(run.transcript).toBe(transcript);

  fireEvent.click(screen.getByRole("button", { name: "Next occurrence" }));
  expect(document.querySelector('mark[aria-current="true"]')?.textContent).toBe("denied");
  fireEvent.click(screen.getByRole("button", { name: "Previous occurrence" }));

  fireEvent.click(screen.getByRole("button", { name: "Run again with my changes" }));
  await waitFor(() => expect(onRetry).toHaveBeenCalledWith("The key is reviewed; the second key is denied."));
});

test("removes only the selected occurrence after an explicit action", async () => {
  const onRetry = vi.fn(async () => {});
  render(<BlockedPanel run={runWithLocations()} onRetry={onRetry} />);

  fireEvent.click(screen.getByRole("button", { name: "Remove this occurrence" }));
  expect(screen.getByText("This occurrence was removed from your draft.")).toBeTruthy();
  expect(document.querySelectorAll("mark")).toHaveLength(1);

  fireEvent.click(screen.getByRole("button", { name: "Run again with my changes" }));
  await waitFor(() => expect(onRetry).toHaveBeenCalledWith("The key is ; the second key is denied."));
});

test("rejects a location whose supplied excerpt does not match the stored transcript", () => {
  const run = makeRun({
    result: {
      blocking_issues: [{
        code: "REVIEW",
        source: "Proposal",
        message: "A backend-provided issue.",
        occurrences: [{ start_utf16: 0, end_utf16: 4, text: "fabricated" }],
      }],
    },
  });
  const { container } = render(<BlockedPanel run={run} onRetry={vi.fn(async () => {})} />);

  expect(screen.getByText(/No validated transcript location was supplied/)).toBeTruthy();
  expect(container.querySelector("mark")).toBeNull();
  expect(container.textContent).not.toContain("fabricated");
});

test("shows a safe retry failure instead of the thrown exception", async () => {
  const onRetry = vi.fn(async () => {
    throw new Error("Sensitive raw exception details");
  });
  const { container } = render(<BlockedPanel run={makeRun()} onRetry={onRetry} />);

  fireEvent.click(screen.getByRole("button", { name: "Run again with the same input" }));

  expect(await screen.findByText(/We couldn't start a new run/)).toBeTruthy();
  expect(container.textContent).not.toContain("Sensitive raw exception details");
});


test("shows safe catalog recovery advice without changing the transcript", () => {
  render(<BlockedPanel run={makeRun({
    status: "failed",
    error: "Estimation referenced a component outside the approved catalog.",
    result: null,
  })} onRetry={vi.fn(async () => {})} />);
  expect(screen.getByText(/No plan or price was produced/)).toBeTruthy();
  expect(screen.getByRole("textbox", { name: "Transcript" })).toHaveProperty("value", transcript);
});

test("explains incomplete estimates without revealing internal requirement identifiers", () => {
  render(<BlockedPanel run={makeRun({
    status: "failed",
    error: "Estimation repair left in-scope requirements without a work item.",
    result: null,
  })} onRetry={vi.fn(async () => {})} />);
  expect(screen.getByText(/corrected estimate still does not cover all required work/)).toBeTruthy();
  expect(screen.getByRole("textbox", { name: "Transcript" })).toHaveProperty("value", transcript);
});

test("offers rechecking only for an eligible saved draft and does not retry the chain", async () => {
  const onRevalidate = vi.fn(async () => {});
  const onRetry = vi.fn(async () => {});
  const { rerender } = render(<BlockedPanel run={makeRun()} onRetry={onRetry} onRevalidate={onRevalidate} />);
  expect(screen.queryByRole("button", { name: "Recheck saved proposal" })).toBeNull();
  rerender(<BlockedPanel run={makeRun({ can_revalidate_proposal: true })} onRetry={onRetry} onRevalidate={onRevalidate} />);
  fireEvent.click(screen.getByRole("button", { name: "Recheck saved proposal" }));
  await waitFor(() => expect(onRevalidate).toHaveBeenCalledTimes(1));
  expect(onRetry).not.toHaveBeenCalled();
});

test("rebuilds a first offer from saved scope and price, not the rejected wording", async () => {
  const onRevalidate = vi.fn(async () => {});
  const onRetry = vi.fn(async () => {});
  render(<BlockedPanel run={makeRun({ can_revalidate_proposal: true, can_rebuild_public_proposal: true })}
    onRetry={onRetry} onRevalidate={onRevalidate} />);
  expect(screen.getByText(/saved scope and price, not the rejected text/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Rebuild draft from saved estimate" }));
  await waitFor(() => expect(onRevalidate).toHaveBeenCalledTimes(1));
  expect(onRetry).not.toHaveBeenCalled();
});

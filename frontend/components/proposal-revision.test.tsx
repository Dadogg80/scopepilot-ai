import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ProposalRevision } from "./proposal-revision";
import { api } from "@/lib/api";

vi.mock("@/lib/api", () => ({
  api: vi.fn(), json: (data: unknown) => ({ method: "POST", body: JSON.stringify(data) }),
}));
afterEach(() => { cleanup(); vi.resetAllMocks(); });

test("wording changes are visible before a separate explicit save", async () => {
  const openRevision = vi.fn();
  vi.mocked(api).mockResolvedValueOnce({
    preview_id: "preview", changes: [{ location: "Summary", before: "Use Resent", after: "Use Resend" }],
  }).mockResolvedValueOnce({ run_id: "new" });
  render(<ProposalRevision id="old" approved openRevision={openRevision} />);
  fireEvent.click(screen.getByText("Discuss changes"));
  fireEvent.click(screen.getByRole("checkbox", { name: "Replace Resent with Resend" }));
  fireEvent.click(screen.getByRole("button", { name: "Preview wording changes" }));
  expect(await screen.findByText("Use Resend")).toBeTruthy();
  expect(openRevision).not.toHaveBeenCalled();
  expect(api).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "Save as new proposal draft" }));
  await waitFor(() => expect(openRevision).toHaveBeenCalledWith("new"));
  expect(api).toHaveBeenLastCalledWith("/runs/old/proposal-revision", expect.objectContaining({ method: "POST" }));
});

test("a scope change is discussed but cannot use the wording save flow", async () => {
  vi.mocked(api).mockResolvedValue({ impact: "scope", reply: "Reassess the effort." });
  render(<ProposalRevision id="old" approved={false} openRevision={vi.fn()} />);
  fireEvent.click(screen.getByText("Discuss changes"));
  fireEvent.change(screen.getByLabelText("Change or question"), { target: { value: "Add automated sending" } });
  fireEvent.click(screen.getByRole("button", { name: "Discuss" }));
  expect(await screen.findByText(/Review scope and estimates first/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Save as new proposal draft" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Build checklist from approved proposal" })).toBeNull();
  expect(api).toHaveBeenCalledTimes(1);
});

test("scope addition starts re-estimation only after explicit confirmation", async () => {
  const openScopeRun = vi.fn();
  vi.mocked(api).mockResolvedValueOnce({
    preview_id: "preview", base_version: "1", requirement: { id: "FR-2", text: "Export a monthly CSV." },
  }).mockResolvedValueOnce({ run_id: "revision" });
  render(<ProposalRevision id="old" approved openRevision={vi.fn()} openScopeRun={openScopeRun} />);
  fireEvent.click(screen.getByText("Add a requirement and re-estimate"));
  fireEvent.change(screen.getByLabelText("New functional requirement"), { target: { value: "Export a monthly CSV." } });
  fireEvent.click(screen.getByRole("button", { name: "Preview scope change" }));
  const confirmation = await screen.findByRole("button", { name: "Confirm scope change and re-estimate" });
  expect(openScopeRun).not.toHaveBeenCalled();
  expect(api).toHaveBeenCalledTimes(1);
  fireEvent.click(confirmation);
  await waitFor(() => expect(openScopeRun).toHaveBeenCalledWith("revision"));
  expect(api).toHaveBeenLastCalledWith("/runs/old/scope-revision", expect.objectContaining({ method: "POST" }));
});

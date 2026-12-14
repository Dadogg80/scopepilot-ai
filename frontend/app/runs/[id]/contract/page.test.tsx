import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Contract from "./page";
import { api } from "@/lib/api";

vi.mock("next/navigation", () => ({ useParams: () => ({ id: "test-run" }) }));
vi.mock("@/lib/api", () => ({ api: vi.fn(), json: vi.fn() }));

afterEach(() => { cleanup(); vi.resetAllMocks(); });

test("opening a saved contract shows the document without submitting a POST", async () => {
  vi.mocked(api).mockResolvedValue({ document: "# Synthetic agreement\n\nTest Street" });
  render(<Contract />);
  expect(await screen.findByRole("heading", { name: "Synthetic agreement" })).toBeTruthy();
  expect(screen.getByText("Test Street")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Create contract draft" })).toBeNull();
  expect(api).toHaveBeenCalledTimes(1);
  expect(api).toHaveBeenCalledWith("/runs/test-run/contract", { signal: expect.any(AbortSignal) });
});

test("an approved offer with no saved draft gets the creation form", async () => {
  vi.mocked(api).mockResolvedValue({ document: null });
  render(<Contract />);
  expect(await screen.findByRole("button", { name: "Create contract draft" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Download .md" })).toBeNull();
});

test("a failed read is not shown as an empty document or a create form", async () => {
  vi.mocked(api).mockRejectedValue(new Error("Could not retrieve the contract draft"));
  render(<Contract />);
  expect((await screen.findByRole("alert")).textContent).toContain("Could not retrieve the contract draft");
  expect(screen.getByRole("button", { name: "Try loading again" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Create contract draft" })).toBeNull();
});

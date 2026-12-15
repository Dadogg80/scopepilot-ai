import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SetupCostConversation } from "./setup-cost-conversation";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
function reply(text: string) {
  fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send answer" }));
}

test("asks in sequence, answers a follow-up without losing the step, and calculates without sending cost to the model", async () => {
  const fetcher = vi.spyOn(globalThis, "fetch")
    .mockResolvedValueOnce(Response.json({ reply: "Use the contracted monthly invoice amount." }))
    .mockResolvedValueOnce(Response.json({ currency: "NOK", saved: false, average_monthly_cost: "120.00", annual_cost: "1440.00" }));
  const save = vi.spyOn(Storage.prototype, "setItem");
  render(<SetupCostConversation />);
  expect(screen.getByText(/How many resources/)).toBeTruthy();
  reply("2");
  fireEvent.click(screen.getByRole("button", { name: "Contractor" }));
  expect(screen.getByText(/agreed total monthly cost/)).toBeTruthy();
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Ask a question" }));
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Which amount should I use?" } });
  fireEvent.click(screen.getByRole("button", { name: "Ask Setup Agent" }));
  expect(await screen.findByText("Use the contracted monthly invoice amount.")).toBeTruthy();
  const [questionPath, questionOpts] = fetcher.mock.calls[0];
  expect(questionPath).toBe("/api/setup/resource-cost/question");
  expect(JSON.parse(String(questionOpts?.body))).toEqual({ step: "monthly_cost", question: "Which amount should I use?" });
  fireEvent.click(screen.getByRole("button", { name: "Return to Setup" }));
  reply("120");
  expect(await screen.findByText(/NOK 120.00 per month/)).toBeTruthy();
  expect(fetcher.mock.calls[1][0]).toBe("/api/setup/resource-cost/preview");
  expect(JSON.parse(String(fetcher.mock.calls[1][1]?.body))).toEqual({ kind: "contractor", currency: "NOK", monthly_cost: "120" });
  expect(within(screen.getByRole("log")).queryByText("120")).toBeNull();
  expect(save).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Next resource" }));
  expect(screen.getByText(/Resource 2 of 2/)).toBeTruthy();
});

test("does not forward a question with amounts", () => {
  const fetcher = vi.spyOn(globalThis, "fetch");
  render(<SetupCostConversation />);
  fireEvent.click(screen.getByRole("button", { name: "Ask a question" }));
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Is 120 correct?" } });
  fireEvent.click(screen.getByRole("button", { name: "Ask Setup Agent" }));
  expect(screen.getByRole("alert").textContent).toContain("Enter amounts only");
  expect(fetcher).not.toHaveBeenCalled();
});

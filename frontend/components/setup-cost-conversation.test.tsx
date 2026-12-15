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

test("reviews the complete resource profile before an explicit, idempotent save", async () => {
  let draft: Record<string, unknown>;
  let resource: Record<string, unknown>;
  const request = vi.spyOn(globalThis, "fetch").mockImplementation(async (path, opts) => {
    if (path === "/api/setup/resource-cost/preview") {
      return Response.json({ currency: "NOK", saved: false, average_monthly_cost: "123.45", annual_cost: "1481.40" });
    }
    if (path === "/api/setup/resources/review") {
      draft = JSON.parse(String(opts?.body));
      resource = (draft.resources as Record<string, unknown>[])[0];
      expect(resource).toMatchObject({ label: "Tester A", roles: ["tester"], weekly_hours: "40",
        cost: { kind: "contractor", currency: "NOK", monthly_cost: "123.45" } });
      return Response.json({ approval_id: draft.approval_id, saved: false, review_token: "a".repeat(64),
        resources: [{ ...resource, average_monthly_cost: "123.45", annual_cost: "1481.40", weekly_hours: "40.00" }],
        details: [{ annual_components: { contractor_invoice: "1481.40" }, assumptions: { monthly_cost: "123.45" } }],
      });
    }
    if (path === "/api/setup/resources/approve") {
      expect(JSON.parse(String(opts?.body))).toEqual({ draft, review_token: "a".repeat(64), confirmed: true });
      return Response.json({ approval_id: draft.approval_id, saved: true, count: 1 });
    }
    throw new Error("Unexpected request");
  });
  const save = vi.spyOn(Storage.prototype, "setItem");
  render(<SetupCostConversation saveEnabled />);
  reply("1");
  reply("Tester A");
  fireEvent.click(screen.getByRole("checkbox", { name: "Tester" }));
  fireEvent.click(screen.getByRole("button", { name: "Continue with selected roles" }));
  reply("40");
  fireEvent.click(screen.getByRole("button", { name: "Contractor" }));
  reply("123,45");
  expect(await screen.findByText(/NOK 123.45 per month on average/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Review all resources" }));
  const saveButton = await screen.findByRole("button", { name: "Confirm and save resources" }) as HTMLButtonElement;
  expect(saveButton.disabled).toBe(true);
  expect(screen.getByText("Tester A: NOK 123.45 per month")).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed these resource/ }));
  fireEvent.click(saveButton);
  expect(await screen.findByText(/Saved resources: 1/)).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(3);
  expect(save).not.toHaveBeenCalled();
});

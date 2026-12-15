import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ResourceCostPreview } from "./resource-cost-preview";
import CompanyPricingPage from "@/app/settings/company-pricing/page";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
});

function contractor(amount: string) {
  fireEvent.change(screen.getByLabelText("Resource type"), { target: { value: "contractor" } });
  const input = screen.getByLabelText("Monthly cost (NOK)") as HTMLInputElement;
  fireEvent.change(input, { target: { value: amount } });
  return input;
}

test("only shows the cost form when its environment is explicitly enabled", () => {
  vi.stubEnv("SETUP_RESOURCE_COST_PREVIEW", undefined);
  const { unmount } = render(<CompanyPricingPage />);
  expect(screen.queryByRole("heading", { name: "Resource cost preview" })).toBeNull();
  unmount();
  vi.stubEnv("SETUP_RESOURCE_COST_PREVIEW", "1");
  render(<CompanyPricingPage />);
  expect(screen.getByRole("heading", { name: "Resource cost preview" })).toBeTruthy();
});

test("sends only explicit inputs on demand, shows the breakdown and never saves", async () => {
  const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({
    currency: "NOK", saved: false, annual_components: { contractor_invoice: "3853.08" },
    annual_cost: "3853.08", average_monthly_cost: "321.09",
  }));
  const save = vi.spyOn(Storage.prototype, "setItem");
  render(<ResourceCostPreview />);
  const input = contractor("321,09");
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Calculate resource cost" }));
  expect(await screen.findByRole("heading", { name: /Average monthly cost.*321\.09/ })).toBeTruthy();
  expect(request).toHaveBeenCalledExactlyOnceWith("/api/setup/resource-cost/preview", {
    method: "POST", headers: { "Content-Type": "application/json", "x-scopepilot-client": "web" },
    cache: "no-store", body: JSON.stringify({ kind: "contractor", currency: "NOK", monthly_cost: "321.09" }),
  });
  expect(screen.getByText("Contractor invoice")).toBeTruthy();
  expect(save).not.toHaveBeenCalled();
  fireEvent.change(input, { target: { value: "321.10" } });
  expect(screen.queryByRole("status")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Clear inputs" }));
  expect(input.value).toBe("");
});

test("does not send an incomplete form or show an untrusted cost response", async () => {
  const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({
    currency: "EUR", saved: true, annual_cost: "100.00",
  }));
  render(<ResourceCostPreview />);
  fireEvent.click(screen.getByRole("button", { name: "Calculate resource cost" }));
  expect(screen.getByRole("alert").textContent).toContain("Complete every field");
  expect(request).not.toHaveBeenCalled();
  contractor("100");
  fireEvent.click(screen.getByRole("button", { name: "Calculate resource cost" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Nothing was saved");
  expect(screen.queryByRole("status")).toBeNull();
});

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CompanyPricingPreview } from "@/components/company-pricing-preview";
import CompanyPricingPage from "@/app/settings/company-pricing/page";
import { setupV5Example } from "@/lib/setup-agent-v5-example";
import type { ProposedRecord } from "@/lib/company-pricing-proposal";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const valid: ProposedRecord[] = [
  { key: "company.name", value: "Example AS", sourceReference: "synthetic company" },
  { key: "rateCard.currency", value: "NOK", sourceReference: "synthetic card" },
  { key: "rateCard.roles.dev.role", value: "Developer", sourceReference: "synthetic role" },
  { key: "rateCard.roles.dev.hourlySalesRate", value: "1200", sourceReference: "synthetic rate" },
  { key: "rateCard.roles.dev.currency", value: "NOK", sourceReference: "synthetic rate" },
];

test("reviews a valid NOK proposal with optional company fields without saving, applying, or calling an API", () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  const localSpy = vi.spyOn(Storage.prototype, "setItem");
  const { unmount } = render(<CompanyPricingPreview initialRecords={valid} />);
  expect((screen.getByLabelText("Company address (optional)") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Company registration number (optional)") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Target margin (%)") as HTMLInputElement).value).toBe("35");
  expect(screen.getByText("Source: synthetic rate")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByRole("status").textContent).toContain("valid, but not approved");
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(localSpy).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Target margin (%)"), { target: { value: "40" } });
  expect((screen.getByLabelText("Target margin (%)") as HTMLInputElement).value).toBe("40");
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(localSpy).not.toHaveBeenCalled();
  unmount();
  render(<CompanyPricingPreview initialRecords={valid} />);
  expect((screen.getByLabelText("Target margin (%)") as HTMLInputElement).value).toBe("35");
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(localSpy).not.toHaveBeenCalled();
});

test("requires a positive rate and keeps the initial NOK example unknown", () => {
  render(<CompanyPricingPreview />);
  const rate = screen.getByLabelText("Hourly sales rate (NOK)") as HTMLInputElement;
  expect(rate.value).toBe("");
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByText("Enter an hourly sales rate greater than zero.")).toBeTruthy();
  for (const invalid of ["0", "-1", "abc"]) {
    fireEvent.change(rate, { target: { value: invalid } });
    expect(screen.getByRole("alert")).toBeTruthy();
  }
  fireEvent.change(rate, { target: { value: "1200" } });
  expect(screen.getByRole("status").textContent).toContain("valid, but not approved");
});

test("flags mixed currencies without relabelling or converting and clears the amount on replacement", () => {
  const mixed = valid.map((record) => record.key.endsWith(".currency") && record.key !== "rateCard.currency"
    ? { ...record, value: "EUR" } : record);
  render(<CompanyPricingPreview initialRecords={mixed} />);
  const group = screen.getByRole("group", { name: "Role 1" });
  expect((within(group).getByLabelText("Hourly sales rate (EUR)") as HTMLInputElement).value).toBe("1200");
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(within(group).getByText("This rate is in EUR; replace it with a new NOK rate.")).toBeTruthy();
  fireEvent.click(within(group).getByRole("button", { name: "Replace with NOK rate" }));
  expect((within(group).getByLabelText("Hourly sales rate (NOK)") as HTMLInputElement).value).toBe("");
  expect(screen.getByRole("alert")).toBeTruthy();
});

test("reports missing company name, duplicate roles and invalid target margin", () => {
  render(<CompanyPricingPreview initialRecords={valid} />);
  fireEvent.change(screen.getByLabelText("Company name"), { target: { value: " " } });
  fireEvent.change(screen.getByLabelText("Target margin (%)"), { target: { value: "100" } });
  fireEvent.click(screen.getByRole("button", { name: "Add role" }));
  const second = screen.getByRole("group", { name: "Role 2" });
  fireEvent.change(within(second).getByLabelText("Role"), { target: { value: " DEVELOPER " } });
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByText("Enter a company name.")).toBeTruthy();
  expect(screen.getByText("Enter a target margin from 0 up to, but not including, 100%.")).toBeTruthy();
  expect(within(second).getByText("Each role must be unique.")).toBeTruthy();
});


test("the Setup route renders a synthetic v5 proposal, rejects mixed input, and supports in-memory correction", () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  render(<CompanyPricingPage />);
  expect(screen.getByRole("heading", { name: "Synthetic Setup v5 response" })).toBeTruthy();
  expect(screen.getByText("Original rate evidence: Designer: 90 EUR per hour")).toBeTruthy();
  const senior = screen.getByRole("group", { name: "Role 1" });
  expect((within(senior).getByLabelText("Hourly sales rate (NOK)") as HTMLInputElement).value).toBe("1200");
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByRole("alert")).toBeTruthy();
  const designer = screen.getByRole("group", { name: "Role 2" });
  const tester = screen.getByRole("group", { name: "Role 3" });
  expect((within(designer).getByLabelText("Hourly sales rate (EUR)") as HTMLInputElement).value).toBe("");
  for (const group of [designer, tester]) {
    fireEvent.click(within(group).getByRole("button", { name: "Replace with NOK rate" }));
    fireEvent.change(within(group).getByLabelText("Hourly sales rate (NOK)"), { target: { value: "1000" } });
  }
  expect(screen.getByRole("status").textContent).toContain("valid, but not approved");
  expect(screen.getByText("Original rate evidence: Designer: 90 EUR per hour")).toBeTruthy();
  expect(fetchSpy).not.toHaveBeenCalled();
});

test("loads one live fictional result on demand without sending or saving form edits", async () => {
  const request = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json(setupV5Example));
  const save = vi.spyOn(Storage.prototype, "setItem");
  render(<CompanyPricingPreview initialRecords={valid} liveTestEnabled />);
  fireEvent.change(screen.getByLabelText("Company name"), { target: { value: "Unsaved edit" } });
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /run live test/i }));
  await screen.findByRole("heading", { name: /live Setup v5 response/i });
  expect(request).toHaveBeenCalledExactlyOnceWith("/api/setup/company-pricing/test", {
    method: "POST", headers: { "x-scopepilot-client": "web" },
  });
  expect((screen.getByLabelText("Company name") as HTMLInputElement).value).toBe("Example Consulting AS");
  expect(save).not.toHaveBeenCalled();
});

test("keeps the current edited draft when the live result is unusable", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({ invalid: true }));
  render(<CompanyPricingPreview initialRecords={valid} liveTestEnabled />);
  fireEvent.change(screen.getByLabelText("Company name"), { target: { value: "Unsaved edit" } });
  fireEvent.click(screen.getByRole("button", { name: /run live test/i }));
  expect((await screen.findByRole("alert")).textContent).toContain("Your preview is unchanged");
  expect((screen.getByLabelText("Company name") as HTMLInputElement).value).toBe("Unsaved edit");
});

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { CompanyPricingPreview } from "@/components/company-pricing-preview";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function selectNok() {
  fireEvent.change(screen.getByLabelText("Setup currency"), { target: { value: "NOK" } });
}

function replaceRatesWithNok() {
  const groups = screen.getAllByRole("group");
  groups.forEach((group, index) => {
    fireEvent.click(within(group).getByRole("button", { name: "Replace with NOK rate" }));
    fireEvent.change(within(group).getByLabelText("Hourly sales rate (NOK)"), { target: { value: String(1000 + index * 100) } });
  });
}

test("reviews a valid NOK setup without saving or calling an API", () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  const storageSpy = vi.spyOn(Storage.prototype, "setItem");
  render(<CompanyPricingPreview />);
  selectNok();
  replaceRatesWithNok();
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByRole("status").textContent).toContain("preview is valid");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(storageSpy).not.toHaveBeenCalled();
});

test("reports a missing hourly rate for a listed role and clears the error after correction", () => {
  render(<CompanyPricingPreview />);
  const group = screen.getByRole("group", { name: "Role 1" });
  const rate = within(group).getByLabelText("Hourly sales rate (EUR)");
  fireEvent.change(rate, { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByRole("alert").textContent).toContain("1 issue");
  expect(rate.getAttribute("aria-invalid")).toBe("true");
  expect(within(group).getByText("Enter an hourly sales rate greater than zero.")).toBeTruthy();
  fireEvent.change(rate, { target: { value: "120" } });
  expect(screen.getByRole("status").textContent).toContain("preview is valid");
});

test("a currency change preserves existing amounts and currencies and flags mixed rates", () => {
  render(<CompanyPricingPreview />);
  selectNok();
  const first = screen.getByRole("group", { name: "Role 1" });
  expect((within(first).getByLabelText("Hourly sales rate (EUR)") as HTMLInputElement).value).toBe("120");
  fireEvent.click(within(first).getByRole("button", { name: "Replace with NOK rate" }));
  const newRate = within(first).getByLabelText("Hourly sales rate (NOK)") as HTMLInputElement;
  expect(newRate.value).toBe("");
  fireEvent.change(newRate, { target: { value: "1400" } });
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByRole("alert").textContent).toContain("5 issues");
  const second = screen.getByRole("group", { name: "Role 2" });
  expect((within(second).getByLabelText("Hourly sales rate (EUR)") as HTMLInputElement).value).toBe("69");
  expect(within(second).getByText("This rate is in EUR; replace it with a new NOK rate.")).toBeTruthy();
});

test("reports missing details, duplicate roles and invalid target margin", () => {
  render(<CompanyPricingPreview />);
  fireEvent.change(screen.getByLabelText("Company name"), { target: { value: " " } });
  fireEvent.change(screen.getByLabelText("Target margin (%)"), { target: { value: "100" } });
  const second = screen.getByRole("group", { name: "Role 2" });
  fireEvent.change(within(second).getByLabelText("Role"), { target: { value: "  SENIOR DEVELOPER " } });
  fireEvent.click(screen.getByRole("button", { name: "Review setup" }));
  expect(screen.getByText("Enter a company name.")).toBeTruthy();
  expect(screen.getByText("Enter a target margin from 0 up to, but not including, 100%.")).toBeTruthy();
  expect(within(second).getByText("Each role must be unique.")).toBeTruthy();
});

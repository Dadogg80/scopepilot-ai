"use client";

import { useState, type FormEvent } from "react";

const employeeFields = [
  ["gross_monthly_pay", "Gross monthly pay (NOK)"],
  ["annual_vacation_salary_deduction", "Annual salary deduction for vacation (NOK)"],
  ["annual_holiday_pay_basis", "Annual holiday pay basis (NOK)"],
  ["holiday_pay_percent", "Holiday pay (%)"],
  ["employer_contribution_percent", "Employer contribution (%)"],
  ["annual_pension_cost", "Annual pension cost (NOK)"],
  ["annual_insurance_cost", "Annual insurance cost (NOK)"],
  ["annual_other_cost", "Other annual costs (NOK)"],
] as const;
const directFields = [["monthly_cost", "Monthly cost (NOK)"]] as const;
const labels: Record<string, string> = {
  salary_after_vacation_deduction: "Salary after vacation deduction",
  holiday_pay: "Holiday pay",
  employer_contribution_on_pay: "Employer contribution on pay",
  pension: "Pension",
  employer_contribution_on_pension: "Employer contribution on pension",
  insurance: "Insurance",
  other: "Other costs",
  contractor_invoice: "Contractor invoice",
  complete_cost: "Already-complete cost",
};
const currency = new Intl.NumberFormat("en-GB", { style: "currency", currency: "NOK" });
const cost = (value: string) => currency.format(Number(value));
type Kind = "employee" | "contractor" | "complete_cost";
type Preview = { annual_components: Record<string, string>; annual_cost: string; average_monthly_cost: string };

function money(value: unknown): value is string {
  return typeof value === "string" && /^\d{1,11}\.\d{2}$/.test(value);
}

function isPreview(value: unknown): value is Preview {
  if (!value || typeof value !== "object") return false;
  const row = value as Record<string, unknown>;
  const parts = row.annual_components;
  return row.currency === "NOK" && row.saved === false && money(row.annual_cost) && money(row.average_monthly_cost) &&
    !!parts && typeof parts === "object" && !Array.isArray(parts) &&
    Object.keys(parts).length > 0 &&
    Object.entries(parts).every(([key, amount]) => Object.hasOwn(labels, key) && money(amount));
}

export function ResourceCostPreview() {
  const [kind, setKind] = useState<Kind>("employee");
  const [values, setValues] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Preview>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const fields = kind === "employee" ? employeeFields : directFields;

  function reset() {
    setValues({});
    setResult(undefined);
    setError("");
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setResult(undefined);
    setError("");
    const payload = Object.fromEntries(fields.map(([key]) => [key, (values[key] ?? "").trim().replace(",", ".")]));
    const missing = fields.find(([key]) => !payload[key]);
    if (missing) {
      setError("Complete every field. Enter 0 for a cost or rate that does not apply.");
      return;
    }
    const invalid = fields.find(([key]) => !(key.endsWith("_percent")
      ? /^(?:0|[1-9][0-9]{0,2})(?:\.\d{1,4})?$/.test(payload[key]) && Number(payload[key]) <= 100
      : /^(?:0|[1-9][0-9]{0,8})(?:\.\d{1,2})?$/.test(payload[key])));
    if (invalid) {
      setError(`Check the value for ${invalid[1]}.`);
      return;
    }
    setPending(true);
    try {
      const response = await fetch("/api/setup/resource-cost/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json", "x-scopepilot-client": "web" },
        cache: "no-store",
        body: JSON.stringify({ kind, currency: "NOK", ...payload }),
      });
      if (response.status === 422) {
        setError("Check your inputs. Use gross pay, and make sure the vacation deduction is below annual gross pay.");
        return;
      }
      if (!response.ok) throw new Error();
      const data: unknown = await response.json();
      if (!isPreview(data)) throw new Error();
      setResult(data);
    } catch {
      setError("The cost preview is unavailable. Nothing was saved. Try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="card grid gap-4" aria-labelledby="resource-cost-heading">
      <div className="grid gap-1">
        <h2 id="resource-cost-heading">Resource cost preview</h2>
        <p className="help">Calculate a budget for one resource without entering their name. Nothing is saved or used to price offers.</p>
      </div>
      <form autoComplete="off" noValidate onSubmit={calculate}>
        <fieldset disabled={pending} className="grid gap-4">
          <div className="grid gap-1">
            <label htmlFor="resource-cost-kind" className="font-medium">Resource type</label>
            <select id="resource-cost-kind" value={kind} onChange={(event) => { setKind(event.target.value as Kind); reset(); }}>
              <option value="employee">Employee</option>
              <option value="contractor">Contractor</option>
              <option value="complete_cost">Already-complete employer cost</option>
            </select>
          </div>
          <p className="help" id="resource-cost-guidance">{kind === "employee"
            ? "Use gross pay before tax and your applicable annual costs and rates. Enter 0 when an item does not apply."
            : "Enter the actual agreed monthly cost. The preview does not add employee charges."}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {fields.map(([key, label]) => (
              <div key={key} className="grid gap-1">
                <label className="font-medium" htmlFor={`resource-cost-${key}`}>{label}</label>
                <input id={`resource-cost-${key}`} inputMode="decimal" autoComplete="off" required maxLength={14}
                  aria-describedby="resource-cost-guidance" value={values[key] ?? ""} onChange={(event) => {
                    setValues({ ...values, [key]: event.target.value });
                    setResult(undefined);
                    setError("");
                  }} />
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="primary min-h-11">{pending ? "Calculating…" : "Calculate resource cost"}</button>
            <button type="button" className="secondary min-h-11" onClick={reset}>Clear inputs</button>
          </div>
        </fieldset>
      </form>
      {error && <p role="alert" className="text-sm text-bad">{error}</p>}
      {result && <div className="grid gap-2" role="status">
        <h3>Average monthly cost: {cost(result.average_monthly_cost)}</h3>
        <p className="help">Annual budget: {cost(result.annual_cost)}. This is a preview, not a saved cost.</p>
        <dl className="grid gap-1">
          {Object.entries(result.annual_components).map(([key, amount]) => (
            <div key={key} className="flex flex-wrap justify-between gap-x-4">
              <dt>{labels[key]}</dt><dd>{cost(amount)}</dd>
            </div>
          ))}
        </dl>
      </div>}
    </section>
  );
}

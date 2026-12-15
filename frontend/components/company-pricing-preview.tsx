"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

type Currency = "EUR" | "NOK" | "GBP" | "USD";
type Rate = { id: number; role: string; amount: string; currency: Currency };
type Setup = {
  companyName: string;
  companyAddress: string;
  companyOrgNo: string;
  currency: Currency;
  targetMargin: string;
  rates: Rate[];
};

const INITIAL: Setup = {
  companyName: "Example Consulting AS",
  companyAddress: "Examplestreet 1, 0000 Oslo",
  companyOrgNo: "000 000 000",
  currency: "EUR",
  targetMargin: "35",
  rates: [
    { id: 1, role: "Senior developer", amount: "120", currency: "EUR" },
    { id: 2, role: "Developer", amount: "69", currency: "EUR" },
    { id: 3, role: "Junior developer", amount: "51", currency: "EUR" },
    { id: 4, role: "Designer", amount: "77", currency: "EUR" },
    { id: 5, role: "Tester", amount: "60", currency: "EUR" },
    { id: 6, role: "Project manager", amount: "103", currency: "EUR" },
  ],
};

function validate(setup: Setup): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!setup.companyName.trim()) errors.companyName = "Enter a company name.";
  if (!setup.companyAddress.trim()) errors.companyAddress = "Enter a company address.";
  if (!setup.companyOrgNo.trim()) errors.companyOrgNo = "Enter a company registration number.";
  const margin = Number(setup.targetMargin);
  if (!setup.targetMargin.trim() || !Number.isFinite(margin) || margin < 0 || margin >= 100) {
    errors.targetMargin = "Enter a target margin from 0 up to, but not including, 100%.";
  }
  if (!setup.rates.length) errors.rates = "Add at least one role and hourly sales rate.";
  const names = new Set<string>();
  for (const rate of setup.rates) {
    const name = rate.role.trim().toLocaleLowerCase();
    if (!name) errors[`role-${rate.id}`] = "Enter a role.";
    else if (names.has(name)) errors[`role-${rate.id}`] = "Each role must be unique.";
    if (name) names.add(name);
    if (!rate.amount.trim() || !Number.isFinite(Number(rate.amount)) || Number(rate.amount) <= 0) {
      errors[`amount-${rate.id}`] = "Enter an hourly sales rate greater than zero.";
    }
    if (rate.currency !== setup.currency) {
      errors[`currency-${rate.id}`] = `This rate is in ${rate.currency}; replace it with a new ${setup.currency} rate.`;
    }
  }
  return errors;
}

export function CompanyPricingPreview() {
  const [setup, setSetup] = useState<Setup>(INITIAL);
  const [nextId, setNextId] = useState(7);
  const [reviewed, setReviewed] = useState(false);
  const errors = reviewed ? validate(setup) : {};
  const errorCount = Object.keys(errors).length;

  function updateRate(id: number, patch: Partial<Rate>) {
    setSetup((current) => ({
      ...current,
      rates: current.rates.map((rate) => rate.id === id ? { ...rate, ...patch } : rate),
    }));
  }

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setReviewed(true);
  }

  return (
    <div className="grid min-w-0 max-w-4xl gap-6">
      <header className="grid gap-2">
        <Link href="/settings" className="text-sm font-medium text-accent">← Settings</Link>
        <h1>Company &amp; Pricing Setup</h1>
        <p className="help">Review and edit a synthetic example of company details and hourly sales rates.</p>
        <p className="rounded-lg bg-warn-bg p-4 text-sm text-warn">
          Preview only. Nothing is saved or applied to estimates. Changes disappear when you leave or reload this page.
          No setup agent is called.
        </p>
      </header>
      <form noValidate onSubmit={review} className="grid gap-6">
        <section className="card grid gap-4" aria-labelledby="company-heading">
          <div><h2 id="company-heading">Company details</h2><p className="help">Example values only; replace them to explore the setup.</p></div>
          {([
            ["companyName", "Company name"],
            ["companyAddress", "Company address"],
            ["companyOrgNo", "Company registration number"],
          ] as const).map(([field, label]) => (
            <div key={field} className="grid gap-1">
              <label htmlFor={field} className="font-medium">{label}</label>
              <input id={field} value={setup[field]} onChange={(event) => setSetup({ ...setup, [field]: event.target.value })}
                aria-invalid={!!errors[field]} aria-describedby={errors[field] ? `${field}-error` : undefined} />
              {errors[field] && <p id={`${field}-error`} className="text-sm text-bad">{errors[field]}</p>}
            </div>
          ))}
        </section>

        <section className="card grid gap-4" aria-labelledby="pricing-heading">
          <div><h2 id="pricing-heading">Pricing</h2><p className="help">Sales rates are per hour and role; these are not internal cost rates.</p></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1">
              <label htmlFor="currency" className="font-medium">Setup currency</label>
              <select id="currency" value={setup.currency} onChange={(event) => setSetup({ ...setup, currency: event.target.value as Currency })}>
                {(["EUR", "NOK", "GBP", "USD"] as const).map((currency) => <option key={currency}>{currency}</option>)}
              </select>
              <p className="help">Changing currency does not convert or relabel existing rates. Replace each rate with a new amount.</p>
            </div>
            <div className="grid gap-1 content-start">
              <label htmlFor="targetMargin" className="font-medium">Target margin (%)</label>
              <input id="targetMargin" type="number" min="0" max="99.99" step="any" value={setup.targetMargin}
                onChange={(event) => setSetup({ ...setup, targetMargin: event.target.value })}
                aria-invalid={!!errors.targetMargin} aria-describedby={errors.targetMargin ? "targetMargin-error" : undefined} />
              {errors.targetMargin && <p id="targetMargin-error" className="text-sm text-bad">{errors.targetMargin}</p>}
            </div>
          </div>
          <div className="grid gap-3">
            <h3>Hourly sales rates</h3>
            {errors.rates && <p className="text-sm text-bad">{errors.rates}</p>}
            {setup.rates.map((rate, index) => (
              <fieldset key={rate.id} className="grid min-w-0 gap-3 rounded-xl border border-line p-4">
                <legend className="px-1 text-sm font-medium">Role {index + 1}</legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="grid gap-1">
                    <label htmlFor={`role-${rate.id}`} className="font-medium">Role</label>
                    <input id={`role-${rate.id}`} value={rate.role} onChange={(event) => updateRate(rate.id, { role: event.target.value })}
                      aria-invalid={!!errors[`role-${rate.id}`]} aria-describedby={errors[`role-${rate.id}`] ? `role-${rate.id}-error` : undefined} />
                    {errors[`role-${rate.id}`] && <p id={`role-${rate.id}-error`} className="text-sm text-bad">{errors[`role-${rate.id}`]}</p>}
                  </div>
                  <div className="grid gap-1">
                    <label htmlFor={`amount-${rate.id}`} className="font-medium">Hourly sales rate ({rate.currency})</label>
                    <input id={`amount-${rate.id}`} type="number" min="0" step="any" value={rate.amount}
                      onChange={(event) => updateRate(rate.id, { amount: event.target.value })}
                      aria-invalid={!!errors[`amount-${rate.id}`] || !!errors[`currency-${rate.id}`]}
                      aria-describedby={[errors[`amount-${rate.id}`] && `amount-${rate.id}-error`, errors[`currency-${rate.id}`] && `currency-${rate.id}-error`].filter(Boolean).join(" ") || undefined} />
                    {errors[`amount-${rate.id}`] && <p id={`amount-${rate.id}-error`} className="text-sm text-bad">{errors[`amount-${rate.id}`]}</p>}
                    {errors[`currency-${rate.id}`] && <p id={`currency-${rate.id}-error`} className="text-sm text-bad">{errors[`currency-${rate.id}`]}</p>}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {rate.currency !== setup.currency && <button type="button" className="secondary min-h-11" onClick={() => updateRate(rate.id, { currency: setup.currency, amount: "" })}>Replace with {setup.currency} rate</button>}
                  <button type="button" className="secondary min-h-11" onClick={() => setSetup({ ...setup, rates: setup.rates.filter((item) => item.id !== rate.id) })}>Remove role {index + 1}</button>
                </div>
              </fieldset>
            ))}
            <div><button type="button" className="secondary min-h-11" onClick={() => {
              setSetup({ ...setup, rates: [...setup.rates, { id: nextId, role: "", amount: "", currency: setup.currency }] });
              setNextId(nextId + 1);
            }}>Add role</button></div>
          </div>
        </section>
        <div className="grid gap-3">
          <div><button type="submit" className="min-h-11">Review setup</button></div>
          {reviewed && (errorCount
            ? <p role="alert" className="rounded-lg bg-bad-bg p-4 text-bad">Setup needs attention: {errorCount} {errorCount === 1 ? "issue" : "issues"}. See the fields above.</p>
            : <p role="status" className="rounded-lg bg-ok-bg p-4 text-ok">The preview is valid. Nothing has been saved or applied.</p>)}
        </div>
      </form>
    </div>
  );
}

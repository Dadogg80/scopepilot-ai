"use client";

import Link from "next/link";
import { SetupCostConversation } from "@/components/setup-cost-conversation";
import { ResourceCostPreview } from "@/components/resource-cost-preview";
import { useState, type FormEvent } from "react";
import { mapSetupAgentV2, type ProposedRecord } from "@/lib/company-pricing-proposal";
import { prepareSetupV5Preview, type SetupV5PreviewEvidence } from "@/lib/setup-agent-v5";

const INITIAL: ProposedRecord[] = [
  { key: "company.name", value: "Example Consulting AS", sourceReference: "Synthetic example" },
  { key: "rateCard.currency", value: "NOK", sourceReference: "Synthetic example" },
  { key: "rateCard.roles.1.role", value: "Developer", sourceReference: "Synthetic example" },
  { key: "rateCard.roles.1.hourlySalesRate", value: "", sourceReference: "" },
  { key: "rateCard.roles.1.currency", value: "NOK", sourceReference: "Synthetic example" },
];

export function CompanyPricingPreview({ initialRecords = INITIAL, evidence: initialEvidence, liveTestEnabled = false, resourceCostEnabled = false, setupCostChatEnabled = false, setupCostSaveEnabled = false }: {
  initialRecords?: ProposedRecord[];
  evidence?: SetupV5PreviewEvidence;
  liveTestEnabled?: boolean;
  resourceCostEnabled?: boolean;
  setupCostChatEnabled?: boolean;
  setupCostSaveEnabled?: boolean;
}) {
  const [evidence, setEvidence] = useState(initialEvidence);
  const [live, setLive] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testError, setTestError] = useState("");
  const [records, setRecords] = useState(initialRecords);
  const [nextId, setNextId] = useState(2);
  const [reviewed, setReviewed] = useState(false);
  const { proposal, issues } = mapSetupAgentV2({ result: { proposedRecords: records } });
  const errors = reviewed ? issues : [];
  const agentBlocked = evidence?.status === "blocked";

  async function runLiveTest() {
    setTesting(true);
    setTestError("");
    try {
      const response = await fetch("/api/setup/company-pricing/test", {
        method: "POST", headers: { "x-scopepilot-client": "web" },
      });
      if (!response.ok) throw new Error(response.status === 429
        ? "A Setup test just ran or is still running. Try again shortly."
        : "The live Setup test is unavailable. Your preview is unchanged.");
      const preview = prepareSetupV5Preview(await response.json());
      setRecords(preview.records);
      setEvidence(preview.evidence);
      setReviewed(false);
      setNextId(2);
      setLive(true);
    } catch (error) {
      setTestError(error instanceof Error && error.message.startsWith("A Setup test")
        ? error.message : "The live Setup test could not load a valid response. Your preview is unchanged.");
    } finally {
      setTesting(false);
    }
  }

  function update(key: string, value: string) {
    setRecords((current) => [
      ...current.filter((record) => record.key !== key),
      { key, value, sourceReference: "" },
    ]);
  }

  function updateMultiple(changes: ProposedRecord[]) {
    const keys = new Set(changes.map((record) => record.key));
    setRecords((current) => [...current.filter((record) => !keys.has(record.key)), ...changes]);
  }

  function error(key: string) {
    return errors.find((issue) => issue.key === key)?.message;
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
        <p className="help">Review and edit a synthetic proposal. Only the owner can approve configuration.</p>
        <p className="rounded-lg bg-warn-bg p-4 text-sm text-warn">
          Preview only. Nothing is saved or applied to estimates. Changes disappear when you leave or reload this page.
          {liveTestEnabled ? "The live test sends only fixed fictional data." : "No setup agent is called."}
        </p>
      </header>
      {resourceCostEnabled && (setupCostChatEnabled ? <SetupCostConversation saveEnabled={setupCostSaveEnabled} /> : <ResourceCostPreview />)}
      {liveTestEnabled && <section className="card grid gap-2">
        <h2>Test the live Setup agent</h2>
        <p className="help">Uses a fixed example and replaces this temporary preview if successful. Your edits are not sent.</p>
        <button type="button" className="secondary justify-self-start" onClick={runLiveTest} disabled={testing}>
          {testing ? "Running Setup test…" : "Run live test with fictional data"}
        </button>
        {testError && <p role="alert">{testError}</p>}
      </section>}
      {evidence && <section className="card grid gap-2" aria-labelledby="agent-evidence-heading">
        <h2 id="agent-evidence-heading">{live ? "Live Setup v5 response · fictional data" : "Synthetic Setup v5 response"}</h2>
        <p className="help">Original proposal status: {evidence.status.replaceAll("_", " ")}. {live ? "This response came from Foundry." : "Review and edit the example below; this is not a live agent response."}</p>
        {evidence.suppliedRates.map((rate, index) => <p className="help" key={index}>Original rate evidence: {rate}</p>)}
        {!!evidence.questions.length && <ul className="help list-disc pl-5">
          {evidence.questions.map((question, index) => <li key={index}>{question}</li>)}
        </ul>}
      </section>}
      <form noValidate onSubmit={review} className="grid gap-6">
        <section className="card grid gap-4" aria-labelledby="company-heading">
          <div><h2 id="company-heading">Company details</h2><p className="help">Only the name is needed to get started. Some document workflows may require the other fields.</p></div>
          {([
            ["company.name", "Company name", proposal.company.name],
            ["company.address", "Company address (optional)", proposal.company.address],
            ["company.registrationNumber", "Company registration number (optional)", proposal.company.registrationNumber],
          ] as const).map(([key, label, field]) => (
            <div key={key} className="grid gap-1">
              <label htmlFor={key} className="font-medium">{label}</label>
              <input id={key} value={field.rawValue ?? ""} onChange={(event) => update(key, event.target.value)}
                aria-invalid={!!error(key)} aria-describedby={error(key) ? `${key}-error` : undefined} />
              {field.sourceReference && <p className="help">Source: {field.sourceReference}</p>}
              {error(key) && <p id={`${key}-error`} className="text-sm text-bad">{error(key)}</p>}
            </div>
          ))}
        </section>
        <section className="card grid gap-4" aria-labelledby="pricing-heading">
          <div><h2 id="pricing-heading">Pricing</h2><p className="help">One proposed active NOK rate card. Sales rates are hourly, not internal costs.</p></div>
          {proposal.rateCard.currency.sourceReference && <p className="help">Rate card currency source: {proposal.rateCard.currency.sourceReference}</p>}
          {error("rateCard.currency") && <p className="text-sm text-bad">{error("rateCard.currency")}</p>}
          {proposal.rateCard.currency.value !== "NOK" && <div><button type="button" className="secondary min-h-11" onClick={() => update("rateCard.currency", "NOK")}>Set proposed card currency to NOK</button></div>}
          <div className="grid gap-1">
            <label htmlFor="targetMargin" className="font-medium">Target margin (%)</label>
            <input id="targetMargin" inputMode="decimal" value={proposal.targetMarginPercent.rawValue ?? String(proposal.targetMarginPercent.value ?? "")}
              onChange={(event) => update("targetMarginPercent", event.target.value)}
              aria-invalid={!!error("targetMarginPercent")} aria-describedby={error("targetMarginPercent") ? "targetMargin-help targetMargin-error" : "targetMargin-help"} />
            <p id="targetMargin-help" className="help">35% is an editable suggestion, not an approved value.</p>
            {proposal.targetMarginPercent.sourceReference && <p className="help">Source: {proposal.targetMarginPercent.sourceReference}</p>}
            {error("targetMarginPercent") && <p id="targetMargin-error" className="text-sm text-bad">{error("targetMarginPercent")}</p>}
          </div>
          <div className="grid gap-3">
            <h3>Hourly sales rates</h3>
            {error("rateCard.roles") && <p className="text-sm text-bad">{error("rateCard.roles")}</p>}
            {proposal.rateCard.roles.map((rate, index) => {
              const prefix = `rateCard.roles.${rate.id}`;
              const amountKey = `${prefix}.hourlySalesRate`;
              const currencyKey = `${prefix}.currency`;
              return (
                <fieldset key={rate.id} className="grid min-w-0 gap-3 rounded-xl border border-line p-4">
                  <legend className="px-1 text-sm font-medium">Role {index + 1}</legend>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="grid gap-1">
                      <label htmlFor={`${prefix}.role`} className="font-medium">Role</label>
                      <input id={`${prefix}.role`} value={rate.role.rawValue ?? ""} onChange={(event) => update(`${prefix}.role`, event.target.value)}
                        aria-invalid={!!error(`${prefix}.role`)} aria-describedby={error(`${prefix}.role`) ? `${prefix}.role-error` : undefined} />
                      {rate.role.sourceReference && <p className="help">Source: {rate.role.sourceReference}</p>}
                      {error(`${prefix}.role`) && <p id={`${prefix}.role-error`} className="text-sm text-bad">{error(`${prefix}.role`)}</p>}
                    </div>
                    <div className="grid gap-1">
                      <label htmlFor={amountKey} className="font-medium">Hourly sales rate ({rate.currency.value ?? "currency unknown"})</label>
                      <input id={amountKey} inputMode="decimal" value={rate.hourlySalesRate.rawValue ?? ""}
                        onChange={(event) => update(amountKey, event.target.value)}
                        aria-invalid={!!error(amountKey) || !!error(currencyKey)}
                        aria-describedby={[error(amountKey) && `${amountKey}-error`, error(currencyKey) && `${currencyKey}-error`].filter(Boolean).join(" ") || undefined} />
                      {rate.hourlySalesRate.sourceReference && <p className="help">Source: {rate.hourlySalesRate.sourceReference}</p>}
                      {rate.currency.sourceReference && <p className="help">Currency source: {rate.currency.sourceReference}</p>}
                      {error(amountKey) && <p id={`${amountKey}-error`} className="text-sm text-bad">{error(amountKey)}</p>}
                      {error(currencyKey) && <p id={`${currencyKey}-error`} className="text-sm text-bad">{error(currencyKey)}</p>}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {rate.currency.value !== "NOK" && <button type="button" className="secondary min-h-11" onClick={() => updateMultiple([
                      { key: currencyKey, value: "NOK", sourceReference: "" },
                      { key: amountKey, value: "", sourceReference: "" },
                    ])}>Replace with NOK rate</button>}
                    <button type="button" className="secondary min-h-11" onClick={() => setRecords((current) => current.filter((record) => !record.key.startsWith(`${prefix}.`)))}>Remove role {index + 1}</button>
                  </div>
                </fieldset>
              );
            })}
            <div><button type="button" className="secondary min-h-11" onClick={() => {
              let id = nextId;
              while (proposal.rateCard.roles.some((role) => role.id === String(id))) id++;
              updateMultiple([
                { key: `rateCard.roles.${id}.role`, value: "", sourceReference: "" },
                { key: `rateCard.roles.${id}.hourlySalesRate`, value: "", sourceReference: "" },
                { key: `rateCard.roles.${id}.currency`, value: "NOK", sourceReference: "" },
              ]);
              setNextId(id + 1);
            }}>Add role</button></div>
          </div>
        </section>
        <div className="grid gap-3">
          <div><button type="submit" className="min-h-11">Review setup</button></div>
          {reviewed && (agentBlocked
            ? <p role="alert" className="rounded-lg bg-bad-bg p-4 text-bad">The original agent proposal is blocked. Review its questions before continuing.</p>
            : errors.length
            ? <p role="alert" className="rounded-lg bg-bad-bg p-4 text-bad">Setup needs attention: {errors.length} {errors.length === 1 ? "issue" : "issues"}. See the fields above.</p>
            : <p role="status" className="rounded-lg bg-ok-bg p-4 text-ok">The preview is valid, but not approved. Nothing has been saved or applied.</p>)}
        </div>
      </form>
    </div>
  );
}

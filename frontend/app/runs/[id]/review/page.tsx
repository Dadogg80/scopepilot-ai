"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { PriceSplit } from "@/components/charts";
import { Chip, Document, ErrorNote, MarginGauge } from "@/components/ui";
import { download } from "@/lib/download";
import { api, json, type Proposal, type Run } from "@/lib/api";

const LABELS: Record<string, string> = {
  yellow_margin: "I accept a yellow margin",
  red_margin: "I accept a red margin",
  below_floor: "I accept a price below the floor",
  risk_warnings: "I have read the Risk & Quality warnings",
  no_valid_plan: "I accept that there is no valid resource plan",
};

export default function Review() {
  const { id } = useParams<{ id: string }>();
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [accepted, setAccepted] = useState<string[]>([]);
  const [by, setBy] = useState("");
  const [comment, setComment] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const next = await api<Proposal>(`/runs/${id}/proposal`);
      setProposal(next);
      setValidUntil(next.valid_until);
      setRun(await api<Run>(`/runs/${id}`));
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function act(action: () => Promise<void>) {
    setError("");
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  const decide = (decision: string) =>
    act(async () => {
      await api(`/runs/${id}/approval`, json({ decision, by, comment, accept: accepted, valid_until: validUntil }));
      await load();
    });

  const result = run?.result;
  const pricing = result?.financial?.pricing;
  const findings = result?.risk_quality?.findings ?? [];
  const questions = result?.scope_requirements?.open_questions ?? [];
  return (
    <div className="space-y-5">
      <Link href={`/runs/${id}`} className="underline">Back to the run</Link>
      {!proposal && (error ? <ErrorNote>{error}</ErrorNote> : <p role="status">Loading the proposal…</p>)}
      {proposal && (
        <>
          <div className="flex flex-wrap items-center gap-3"><h1>Review proposal, version {proposal.version}</h1><Chip status={proposal.status} /></div>
          <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <section aria-label="Customer view" className="space-y-3">
              <div className="flex items-center justify-between"><h2>What the customer sees</h2>
                <button className="secondary" onClick={() => download(proposal.document, `proposal-v${proposal.version}.md`)}>Download</button></div>
              <Document text={proposal.document} />
              <button className="secondary no-print" onClick={() => window.print()}>Print or save as PDF</button>
            </section>
            <aside aria-label="Decision and internal view" className="space-y-4 xl:sticky xl:top-4 xl:max-h-[calc(100vh-2rem)] xl:overflow-y-auto">
              {error && <ErrorNote>{error}</ErrorNote>}
              {proposal.status === "awaiting_approval" && (
                <div className="card space-y-3 !border-2 !border-accent">
                  <h2>Your decision</h2>
                  {proposal.required_acknowledgements.map((code) => (
                    <label key={code} className="flex items-start gap-2 rounded-md bg-warn-bg p-2">
                      <input type="checkbox" className="mt-1" checked={accepted.includes(code)}
                        onChange={(e) => setAccepted(e.target.checked ? [...accepted, code] : accepted.filter((c) => c !== code))} />
                      {LABELS[code] ?? code}
                    </label>
                  ))}
                  <label className="block">Valid until<input type="date" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} className="mt-1 w-full" /></label>
                  <label className="block">Your name<input value={by} onChange={(e) => setBy(e.target.value)} className="mt-1 w-full" /><span className="help">Recorded in the audit log.</span></label>
                  <label className="block">Comment<textarea value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full" /><span className="help">Needed to reject, ask for changes or accept a warning.</span></label>
                  <button className="approve" onClick={() => decide("approve")}>Approve proposal</button>
                  <div className="grid grid-cols-2 gap-2">
                    <button className="secondary" onClick={() => decide("request_changes")}>Request changes</button>
                    <button className="danger" onClick={() => decide("reject")}>Reject</button>
                  </div>
                </div>
              )}
              {proposal.approved && (
                <div className="card space-y-3 !border-2 !border-accent">
                  <h2>Approved</h2>
                  <Link href={`/runs/${id}/contract`} className="cta block text-center">Continue to the contract</Link>
                  <Link href="/" className="block text-center underline">Done, back to the dashboard</Link>
                </div>
              )}
              <div className="flex items-center gap-2 pt-2"><h2>Internal</h2><span className="rounded-full bg-navy px-2.5 py-0.5 text-xs font-semibold text-white">Never sent</span></div>
              {pricing && (
                <div className="card space-y-3">
                  <MarginGauge percent={pricing.margin_percent} status={pricing.status} />
                  <PriceSplit cost={pricing.total_cost} contribution={pricing.contribution} currency={pricing.currency} />
                  <table className="data"><tbody>
                    {([["Price", pricing.total_price], ["Cost", pricing.total_cost], ["Contribution", pricing.contribution], ["Floor price", pricing.floor_price], ["IP fee", pricing.ip_fee]] as const).map(([k, v]) => (
                      <tr key={k}><th>{k}</th><td className="tabular-nums">{pricing.currency} {v}</td></tr>
                    ))}
                  </tbody></table>
                </div>
              )}
              {questions.length > 0 && (
                <div className="card space-y-2">
                  <h3>Open questions <span className="help">({questions.length})</span></h3>
                  <ul className="list-disc space-y-1 pl-5 text-sm">{questions.map((q) => <li key={q.id}>{q.text}</li>)}</ul>
                  <Link href={`/runs/${id}`} className="help underline">Answer them on the run page</Link>
                </div>
              )}
              {findings.length > 0 && (
                <div className="card space-y-2">
                  <h3>Warnings</h3>
                  {findings.map((f) => <p key={f.id} className="flex items-start gap-2 text-sm"><Chip status={f.severity} /><span>{f.description}</span></p>)}
                </div>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  );
}

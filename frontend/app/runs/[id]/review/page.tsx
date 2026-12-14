"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ProposalRevision } from "@/components/proposal-revision";
import { PriceSplit } from "@/components/charts";
import { Chip, Document, ErrorNote, MarginGauge } from "@/components/ui";
import { download } from "@/lib/download";
import { money } from "@/lib/format";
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
  const router = useRouter();
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [accepted, setAccepted] = useState<string[]>([]);
  const [by, setBy] = useState("");
  const [comment, setComment] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
    setBusy(true);
    try {
      await action();
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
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

  const required = proposal?.required_acknowledgements ?? [];
  const missingAck = required.filter((code) => !accepted.includes(code));
  const hasComment = !!comment.trim();
  const approveBlock = !by.trim() ? "Add your name to approve." : missingAck.length ? "Tick every box above to approve." : required.length && !hasComment ? "Add a comment that justifies the accepted warnings." : "";
  const otherBlock = !hasComment ? "Add a comment to reject or ask for changes." : "";
  const isSuperseded = proposal?.status === "superseded" || run?.approval_status === "superseded";
  const canDecide = proposal?.status === "awaiting_approval" && !isSuperseded;
  const supersedingVersion = run?.lineage_history?.find((entry) => entry.supersedes_run_id === id);
  return (
    <div className="space-y-5">
      <Link href={`/runs/${id}`} className="underline">Back to the run</Link>
      {!proposal && (error ? <ErrorNote>{error}</ErrorNote> : <p role="status">Loading the proposal…</p>)}
      {proposal && (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <h1>Review proposal, version {proposal.version}</h1><Chip status={proposal.status} />
            {canDecide && <a href="#decision" className="ml-auto underline xl:hidden">Go to your decision</a>}
          </div>
          {(proposal.approved || canDecide) && <ProposalRevision key={id} id={id} approved={proposal.approved} openRevision={(runId) => router.push(`/runs/${runId}/review`)} openScopeRun={(runId) => router.push(`/runs/${runId}`)} />}
          <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-8">
              {(pricing || findings.length > 0 || questions.length > 0) && (
                <section aria-labelledby="internal" className="space-y-3 no-print">
                  <div className="flex items-center gap-2"><h2 id="internal">Check before you decide</h2><span className="rounded-full bg-navy px-2.5 py-0.5 text-xs font-semibold text-white">Internal, never sent</span></div>
                  <div className="grid gap-4 md:grid-cols-2">
                    {pricing && (
                      <div className="card space-y-3">
                        <MarginGauge percent={pricing.margin_percent} status={pricing.status} />
                        <PriceSplit cost={pricing.total_cost} contribution={pricing.contribution} currency={pricing.currency} />
                        <table className="data"><tbody>
                          {([["Price", pricing.total_price], ["Cost", pricing.total_cost], ["Contribution", pricing.contribution], ["Floor price", pricing.floor_price], ["IP fee", pricing.ip_fee]] as const).map(([k, v]) => (
                            <tr key={k}><th>{k}</th><td className="text-right tabular-nums">{money(v, pricing.currency, 2)}</td></tr>
                          ))}
                        </tbody></table>
                      </div>
                    )}
                    <div className="space-y-4">
                      {findings.length > 0 && (
                        <div className="card space-y-2">
                          <h3>Risk &amp; Quality warnings <span className="help">({findings.length})</span></h3>
                          {findings.map((f) => <p key={f.id} className="flex items-start gap-2 text-sm"><Chip status={f.severity} /><span>{f.description}</span></p>)}
                        </div>
                      )}
                      {questions.length > 0 && (
                        <div className="card space-y-2">
                          <h3>Open questions <span className="help">({questions.length})</span></h3>
                          <ul className="list-disc space-y-1 pl-5 text-sm">{questions.map((q) => <li key={q.id}>{q.text}</li>)}</ul>
                          <Link href={`/runs/${id}`} className="help underline">Answer them on the run page</Link>
                        </div>
                      )}
                    </div>
                  </div>
                </section>
              )}
              <section aria-label="Customer view" className="space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <div><h2>What the customer sees</h2><p className="help no-print">Read it as the customer will. Nothing above is in the document.</p></div>
                  <button className="secondary" onClick={() => download(proposal.document, `proposal-v${proposal.version}.md`)}>Download</button>
                </div>
                <Document text={proposal.document} />
                <button className="secondary no-print" onClick={() => window.print()}>Print or save as PDF</button>
              </section>
            </div>
            <aside id="decision" aria-label="Decision" className="space-y-4 xl:sticky xl:top-4 xl:max-h-[calc(100vh-2rem)] xl:overflow-y-auto">
              {error && <ErrorNote>{error}</ErrorNote>}
              {canDecide && (
                <div className="card space-y-3 !border-2 !border-accent">
                  <h2>Your decision</h2>
                  {required.length > 0 && (
                    <fieldset className="space-y-2">
                      <legend className="help mb-1">Accept each of these to approve</legend>
                      {required.map((code) => (
                        <label key={code} className="flex items-start gap-2 rounded-md bg-warn-bg p-2 text-warn">
                          <input type="checkbox" className="mt-1" checked={accepted.includes(code)}
                            onChange={(e) => setAccepted(e.target.checked ? [...accepted, code] : accepted.filter((c) => c !== code))} />
                          {LABELS[code] ?? code}
                        </label>
                      ))}
                    </fieldset>
                  )}
                  <label className="block">Valid until<input type="date" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} className="mt-1 w-full" /></label>
                  <label className="block">Your name<input required autoComplete="name" value={by} onChange={(e) => setBy(e.target.value)} className="mt-1 w-full" /><span className="help">Recorded in the audit log.</span></label>
                  <label className="block">Comment<textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full" /><span className="help">Needed to reject, ask for changes or accept a warning.</span></label>
                  <div>
                    <button className="approve" disabled={!!approveBlock || busy} aria-describedby="approve-help" onClick={() => decide("approve")}>{busy ? "Saving…" : "Approve proposal"}</button>
                    <p id="approve-help" className="help mt-1 min-h-5" role="status">{approveBlock}</p>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <button className="secondary" disabled={!!otherBlock || !by.trim() || busy} onClick={() => decide("request_changes")}>Request changes</button>
                    <button className="danger" disabled={!!otherBlock || !by.trim() || busy} onClick={() => decide("reject")}>Reject</button>
                  </div>
                  {otherBlock && <p className="help">{otherBlock}</p>}
                </div>
              )}
              {isSuperseded && (
                <div className="card space-y-3 !border-2 !border-line" role="status">
                  <h2>This proposal was superseded</h2>
                  <p className="help">
                    A newer proposal version replaced this one. Superseded records version history; it is not itself an owner decision.
                    The historical document remains available to read and download below, but approval and contract actions are unavailable for this version.
                  </p>
                  {supersedingVersion && (
                    <Link href={`/runs/${supersedingVersion.id}/review`} className="cta block text-center">
                      View newer version{supersedingVersion.proposal_version ? ` ${supersedingVersion.proposal_version}` : ""}
                    </Link>
                  )}
                  <Link href={`/runs/${id}`} className="block text-center underline">Back to the run</Link>
                </div>
              )}
              {!isSuperseded && !canDecide && (
                <div className="card space-y-3 !border-2 !border-accent" role="status">
                  <h2>{proposal.approved ? "Approved" : "Decision recorded"}</h2>
                  <p className="help">{proposal.approved ? "The proposal is approved. Nothing has been sent to the customer." : "This proposal has been decided. Open the run to see what happens next."}</p>
                  {proposal.approved && <Link href={`/runs/${id}/contract`} className="cta block text-center">Continue to the contract</Link>}
                  <Link href={proposal.approved ? "/" : `/runs/${id}`} className="block text-center underline">{proposal.approved ? "Done, back to the dashboard" : "Back to the run"}</Link>
                </div>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  );
}

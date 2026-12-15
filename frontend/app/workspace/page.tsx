"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Kpi } from "@/components/charts";
import { AttentionQueue, Funnel, MarginHealth, ProjectDocumentLinks } from "@/components/dashboard";
import { Chip, ErrorNote } from "@/components/ui";
import { api, json, type RunVisibility, type RunSummary } from "@/lib/api";
import { amounts, currentProposals, currentRuns, projectRuns, proposalStatus } from "@/lib/dashboard";
import { money, shortDate } from "@/lib/format";

const FILTERS = [["all", "All"], ["awaiting_approval", "Waiting"], ["approved", "Approved"], ["needs_revision", "Revision"], ["blocked", "Blocked"], ["failed", "Failed"]] as const;
const average = (values: number[]) => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0);

export default function Dashboard() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<string>("all");

  useEffect(() => {
    api<RunSummary[]>("/runs").then(setRuns, (problem: Error) => setError(problem.message));
  }, []);

  const [folder, setFolder] = useState<RunVisibility>("active");
  const [saving, setSaving] = useState<string | null>(null);

  useEffect(() => {
    function selectFolderFromHash() {
      const hash = window.location.hash;
      if (hash === "#archive" || hash === "#trash") {
        setFolder(hash === "#archive" ? "archived" : "trash");
        setFilter("all");
        setQuery("");
      } else if (hash === "#all-runs" || !hash) {
        setFolder("active");
      }
    }
    selectFolderFromHash();
    window.addEventListener("hashchange", selectFolderFromHash);
    return () => window.removeEventListener("hashchange", selectFolderFromHash);
  }, []);

  async function move(run: RunSummary, visibility: RunVisibility) {
    setSaving(run.id);
    setError("");
    try {
      await api(`/runs/${run.id}/visibility`, json({ visibility }));
      setRuns((previous) => previous?.map((item) => item.id === run.id ? { ...item, visibility } : item) ?? null);
      window.dispatchEvent(new Event("scopepilot:run-visibility-changed"));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not move run.");
    } finally {
      setSaving(null);
    }
  }

  const all = (runs ?? []).filter((run) => (run.visibility ?? "active") === "active");
  const groups = projectRuns((runs ?? []).filter((run) => (run.visibility ?? "active") === folder));
  const latestRuns = currentRuns(all);
  const proposals = currentProposals(all);
  const waiting = proposals.filter((r) => proposalStatus(r) === "awaiting_approval");
  const approved = proposals.filter((r) => proposalStatus(r) === "approved");
  const open = [...waiting, ...approved];
  const margins = proposals.filter((r) => r.margin_percent).map((r) => Number(r.margin_percent));
  const shown = groups.filter(([r]) => (filter === "all" || r.status === filter) &&
    `${r.customer_name} ${r.project_name}`.toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="space-y-6">
      <section className="hero flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="!text-3xl">From meeting to signed-off proposal</h1>
          <p className="mt-2 max-w-prose text-slate-200">
            {waiting.length ? `${waiting.length} proposal${waiting.length === 1 ? " is" : "s are"} waiting for your decision.` : "Prepare the meeting, record it, and eight agents draft the proposal for you."}
          </p>
        </div>
        <div className="flex gap-2">
          {waiting[0] && <Link href={`/runs/${waiting[0].id}/review`} className="rounded-lg bg-glow px-4 py-2 font-semibold text-navy">Review next</Link>}
          <Link href="/new" className="rounded-lg bg-white px-4 py-2 font-semibold text-navy">Prepare meeting</Link>
        </div>
      </section>

      {error && <ErrorNote>{error}</ErrorNote>}
      {!runs && !error && <div role="status" aria-label="Loading runs" className="grid gap-4 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-28" />)}</div>}

      {runs && !!all.length && <AttentionQueue runs={[...new Map([...latestRuns, ...proposals].map((run) => [run.id, run])).values()]} />}

      {runs && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Kpi label="Current runs" value={latestRuns.length} note={`${approved.length} approved`} />
          <Kpi label="Waiting for you" value={waiting.length} />
          <Kpi label="Pipeline value" value={amounts(open)} note="Waiting and approved, excl. VAT" />
          <Kpi label="Average margin" value={margins.length ? `${average(margins).toFixed(1)} %` : "–"} note="Internal" />
        </div>
      )}

      {runs && !!all.length && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Funnel runs={all} />
          <MarginHealth runs={all} />
        </div>
      )}

      {runs?.length === 0 && (
        <div className="card py-12 text-center">
          <h2>No runs yet</h2>
          <p className="help mx-auto max-w-md">Prepare your first customer meeting with the interview guide. Then record it, upload audio or paste a transcript to get a proposal draft.</p>
          <Link href="/new" className="cta mt-4">Prepare the first meeting</Link>
        </div>
      )}

      {!!runs?.length && (
        <section aria-labelledby="all-runs" className="space-y-4">
          <span id="archive" aria-hidden="true" className="block scroll-mt-4" />
          <span id="trash" aria-hidden="true" className="block scroll-mt-4" />
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="all-runs" className="mr-2">Projects <span className="help">({shown.length})</span></h2>
            <select aria-label="Run folder" value={folder} onChange={(event) => {
              const next = event.target.value as RunVisibility;
              setFolder(next); setFilter("all");
              const hash = next === "archived" ? "#archive" : next === "trash" ? "#trash" : "#all-runs";
              window.history.replaceState(window.history.state, "", hash);
            }}>
              <option value="active">Active</option><option value="archived">Archive</option><option value="trash">Trash</option>
            </select>
            <input type="search" aria-label="Search runs" placeholder="Search customer or project" value={query} onChange={(e) => setQuery(e.target.value)} className="mr-auto w-full max-w-xs" />
            <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-2">
              {FILTERS.map(([id, label]) => {
                const count = id === "all" ? groups.length : groups.filter(([r]) => r.status === id).length;
                if (id !== "all" && !count && filter !== id) return null;
                return <button key={id} type="button" aria-pressed={filter === id} className={filter === id ? "" : "secondary"} onClick={() => setFilter(id)}>{label} <span className="tabular-nums opacity-70">{count}</span></button>;
              })}
            </div>
          </div>
          <ul className="grid gap-4 md:grid-cols-2">
            {shown.map((group) => {
              const run = group[0];
              const stopped = run.status === "blocked" || run.status === "failed";
              const status = run.status;
              return (
                <li key={run.id}>
                  <article className="card lift">
                    <Link href={`/runs/${run.id}`} className="block rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent">
                      <span className="flex items-start justify-between gap-3"><strong className="text-lg">{run.customer_name || "Unnamed"}</strong><Chip status={status} /></span>
                      <span className="help block">{run.project_name || run.id.slice(0, 8)}{run.proposal_version ? ` · Version ${run.proposal_version}` : ""}</span>
                      <span className="mt-4 flex items-end justify-between gap-3">
                        <span className={`text-2xl font-semibold tabular-nums ${stopped ? "text-muted" : ""}`}>{run.total_price ? money(run.total_price, run.currency) : "No price"}</span>
                        {run.margin_status && !stopped && <Chip status={run.margin_status} />}
                      </span>
                      <span className="help mt-2 block">{shortDate(run.created_at)}{stopped ? " · Stopped before a proposal" : ""}</span>
                    </Link>
                    <ProjectDocumentLinks runs={group} />
                    <Link href={`/runs/${run.id}/history`} className="mt-3 inline-block text-sm font-semibold text-accent underline underline-offset-2">
                      View version history<span className="sr-only"> for {run.customer_name || run.id}</span>
                    </Link>
                    <details className="mt-3">
                      <summary className="cursor-pointer">Manage runs ({group.length})</summary>
                      <ul className="mt-2 space-y-3">
                        {group.map((item) => (
                          <li key={item.id} className="flex flex-wrap items-center gap-2">
                            <Link href={`/runs/${item.id}`} className="mr-auto underline">{shortDate(item.created_at)} · {item.id.slice(0, 8)} · {item.status}</Link>
                            {folder !== "active" && <button disabled={!!saving} onClick={() => move(item, "active")}>Restore</button>}
                            {folder === "active" && <button disabled={!!saving} onClick={() => move(item, "archived")}>Archive</button>}
                            {folder !== "trash" && <button disabled={!!saving} onClick={() => move(item, "trash")}>Move to trash</button>}
                          </li>
                        ))}
                      </ul>
                    </details>
                  </article>
                </li>
              );
            })}
          </ul>
          {!shown.length && <p className="help">No runs match. Clear the search or choose another filter.</p>}
        </section>
      )}
    </div>
  );
}

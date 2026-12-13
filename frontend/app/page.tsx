"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Kpi } from "@/components/charts";
import { AttentionQueue, Funnel, MarginHealth } from "@/components/dashboard";
import { Chip, ErrorNote } from "@/components/ui";
import { api, type RunSummary } from "@/lib/api";
import { amounts } from "@/lib/dashboard";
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

  const all = runs ?? [];
  const waiting = all.filter((r) => r.status === "awaiting_approval");
  const approved = all.filter((r) => r.status === "approved");
  const open = [...waiting, ...approved];
  const margins = all.filter((r) => r.margin_percent).map((r) => Number(r.margin_percent));
  const shown = all.filter((r) => (filter === "all" || r.status === filter) &&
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

      {runs && !!all.length && <AttentionQueue runs={all} />}

      {runs && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Kpi label="Runs" value={all.length} note={`${approved.length} approved`} />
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

      {!!all.length && (
        <section aria-labelledby="all-runs" className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="all-runs" className="mr-2">All runs <span className="help">({shown.length})</span></h2>
            <input type="search" aria-label="Search runs" placeholder="Search customer or project" value={query} onChange={(e) => setQuery(e.target.value)} className="mr-auto w-full max-w-xs" />
            <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-2">
              {FILTERS.map(([id, label]) => {
                const count = id === "all" ? all.length : all.filter((r) => r.status === id).length;
                if (id !== "all" && !count && filter !== id) return null;
                return <button key={id} type="button" aria-pressed={filter === id} className={filter === id ? "" : "secondary"} onClick={() => setFilter(id)}>{label} <span className="tabular-nums opacity-70">{count}</span></button>;
              })}
            </div>
          </div>
          <ul className="grid gap-4 md:grid-cols-2">
            {shown.map((run) => {
              const stopped = run.status === "blocked" || run.status === "failed";
              return (
                <li key={run.id}>
                  <Link href={`/runs/${run.id}`} className="card lift block">
                    <span className="flex items-start justify-between gap-3"><strong className="text-lg">{run.customer_name || "Unnamed"}</strong><Chip status={run.status} /></span>
                    <span className="help block">{run.project_name || run.id.slice(0, 8)}</span>
                    <span className="mt-4 flex items-end justify-between gap-3">
                      <span className={`text-2xl font-semibold tabular-nums ${stopped ? "text-muted" : ""}`}>{run.total_price ? money(run.total_price, run.currency) : "No price"}</span>
                      {run.margin_status && !stopped && <Chip status={run.margin_status} />}
                    </span>
                    <span className="help mt-2 block">{shortDate(run.created_at)}{stopped ? " · Stopped before a proposal" : ""}</span>
                  </Link>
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

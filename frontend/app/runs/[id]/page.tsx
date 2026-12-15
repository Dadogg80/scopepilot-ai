"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Kpi } from "@/components/charts";
import { BlockedPanel } from "@/components/blocked";
import { OpenQuestions } from "@/components/open-questions";
import { ProjectVersions } from "@/components/project-versions";
import { useWorkspaceRuns } from "@/components/sidebar";
import { historyStatus, otherProjectSeries } from "@/lib/project-navigation";
import { Pipeline } from "@/components/pipeline";
import { stepResult } from "@/components/results";
import { AGENTS, Steps } from "@/components/steps";
import { Chip, ErrorNote } from "@/components/ui";
import { api, retryRun, type ClarificationAnswer, type Run } from "@/lib/api";
import type { RetryDeferral, RetryReopening } from "@/lib/retry-key-store";
import { money } from "@/lib/format";

export default function RunDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const summaries = useWorkspaceRuns();
  const [run, setRun] = useState<Run | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [error, setError] = useState("");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function poll() {
      try {
        const next = await api<Run>(`/runs/${id}`);
        if (stopped) return;
        setRun(next);
        setError("");
        if (!["queued", "running"].includes(next.status)) return;
      } catch (problem) {
        if (stopped) return;
        setError((problem as Error).message);
      }
      timer = setTimeout(poll, 2000);
    }
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id]);

  const active = run ? ["queued", "running"].includes(run.status) : false;
  useEffect(() => {
    if (!active) return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [active]);

  async function retry(
    transcript?: string,
    answers: ClarificationAnswer[] = [],
    reopenings: RetryReopening[] = [],
    deferrals: RetryDeferral[] = [],
  ) {
    try {
      const { run_id } = await retryRun(id, transcript, run?.transcript, answers, reopenings, deferrals);
      router.push(`/runs/${run_id}`);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  async function revalidate() {
    const { run_id } = await api<{ run_id: string }>(`/runs/${id}/revalidate-proposal`, { method: "POST" });
    router.push(`/runs/${run_id}`);
  }

  if (!run) return error ? <ErrorNote>{error}</ErrorNote> : <p role="status">Loading the run…</p>;

  const done = AGENTS.filter(([name]) => run.steps.some((s) => s.name === name && s.status === "done")).length;
  const times = run.steps.flatMap((s) => [s.started_at, s.ended_at]).filter(Boolean).map((t) => Date.parse(t as string));
  const elapsed = times.length ? Math.round(((active ? now : Math.max(...times)) - Math.min(...times)) / 1000) : 0;
  const history = run.lineage_history ?? [];
  const entry = history.find((version) => version.id === run.id);
  const status = entry ? historyStatus(entry, history) : run.approval_status ?? run.status;
  const pricing = run.result?.financial?.pricing;
  const revision = run.result?.scope_revision;
  const totals = run.result?.estimation?.totals;
  return (
    <div className="max-w-5xl space-y-6">
      <header className="hero space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="!text-3xl">{run.customer_name || `Run ${id.slice(0, 8)}`}</h1>
          <Chip status={status} />
          <span className="ml-auto text-sm tabular-nums text-slate-200">{run.proposal_rechecked_from
            ? "Saved proposal rechecked"
            : `${done} of 8 steps${elapsed > 0 ? `, ${elapsed} s` : ""}`}</span>
        </div>
        {run.project_name && <p className="text-slate-200">{run.project_name}</p>}
        {run.proposal_rechecked_from ? (
          <Link href={`/runs/${run.proposal_rechecked_from}`} className="text-sm underline">View the original run</Link>
        ) : <><div role="progressbar" aria-label="Progress" aria-valuemin={0} aria-valuemax={8} aria-valuenow={done} className="h-1.5 overflow-hidden rounded-full bg-white/20">
          <div className="h-full bg-glow transition-[width] duration-700 motion-reduce:transition-none" style={{ width: `${(done / 8) * 100}%` }} />
        </div>
        <Pipeline steps={run.steps} /></>}
      </header>

      <ProjectVersions history={history} selectedId={run.id} otherRuns={otherProjectSeries(run, summaries)} />

      {revision && <section className="card space-y-3" aria-label="Scope revision comparison">
        <h2>Scope revision comparison</h2>
        <p><strong>{revision.requirement.id}:</strong> {revision.requirement.text}</p>
        <p><Link href={`/runs/${revision.base_run_id}/review`} className="underline">View approved baseline</Link></p>
        <div className="grid gap-3 sm:grid-cols-2">
          {([["Approved baseline", revision.before], ["Revised run", revision.after]] as const).map(([label, values]) => (
            <div key={label}>
              <h3>{label}</h3>
              <p>Estimated effort: {values.hours === null ? "Not available" : `${values.hours} h`}</p>
              <p>Price excl. VAT: {values.price && values.currency ? money(values.price, values.currency) : "Not available"}</p>
              <p>Estimated delivery: {values.delivery ?? "Not available"}</p>
            </div>
          ))}
        </div>
      </section>}

      {pricing && (
        <div className="grid gap-4 sm:grid-cols-3">
          <Kpi label="Price excl. VAT" value={money(pricing.total_price, pricing.currency)} />
          <Kpi label="Margin" value={`${pricing.margin_percent} %`} note="Internal" />
          <Kpi label="Estimated hours" value={totals ? totals.new_build_hours + totals.reuse_hours : "–"} note={totals ? `${totals.reuse_hours} h reuse` : undefined} />
        </div>
      )}

      {status === "awaiting_approval" && (
        <div className="card flex flex-wrap items-center justify-between gap-3 !border-accent">
          <div><h2>The proposal is ready for you</h2><p className="help">Nothing is final until you decide.</p></div>
          <Link href={`/runs/${id}/review`} className="cta">Review &amp; approve</Link>
        </div>
      )}
      {run.approval_status && status !== "awaiting_approval" && (
        <div className="flex flex-wrap gap-3">
          <Link href={`/runs/${id}/review`} className="cta">Open proposal</Link>
          {run.has_contract_draft && status === "approved" &&
            <Link href={`/runs/${id}/contract`} className="cta">Open contract draft</Link>}
        </div>
      )}

      {error && <ErrorNote>{error}</ErrorNote>}
      {status !== "superseded" && (run.status === "failed" || run.status === "blocked") &&
        <BlockedPanel key={run.id} run={run} onRetry={retry} onRevalidate={revalidate} />}
      {!active && status !== "superseded" && <OpenQuestions key={run.id} run={run} onRerun={(answers, reopenings, deferrals) => retry(undefined, answers, reopenings, deferrals)} />}

      <Steps steps={run.steps} now={now} detail={(name) => stepResult(name, run.result)} />
    </div>
  );
}

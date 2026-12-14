import type { RunSummary } from "@/lib/api";

export type Attention = { run: RunSummary; action: string; href: string; detail: string };

const DRAFTED = ["awaiting_approval", "approved", "needs_revision"];

/** Use the explicit proposal decision status when available; execution status remains the fallback. */
export function proposalStatus(run: RunSummary): string {
  return run.approval_status ?? run.status;
}

function createdAtOrder(a: RunSummary, b: RunSummary): number {
  return Date.parse(b.created_at) - Date.parse(a.created_at);
}

/** A stable display-only key; never use names to establish approval lineage. */
export function projectDisplayKey(run: RunSummary): string {
  const customer = run.customer_name.trim().toLowerCase();
  const project = run.project_name.trim().toLowerCase();
  return customer && project ? JSON.stringify([customer, project]) : run.lineage_id || run.id;
}

/** Group independently started runs for display without changing their approval lineage. */
export function projectRuns(runs: RunSummary[]): RunSummary[][] {
  const groups = new Map<string, RunSummary[]>();
  for (const run of [...runs].sort(createdAtOrder)) {
    const key = projectDisplayKey(run);
    const group = groups.get(key);
    if (group) group.push(run);
    else groups.set(key, [run]);
  }
  return [...groups.values()];
}

/** Latest execution per lineage for the current-work list and run counter. */
export function currentRuns(runs: RunSummary[]): RunSummary[] {
  const latest = new Map<string, RunSummary>();
  for (const run of [...runs].sort(createdAtOrder)) {
    const lineage = run.lineage_id || run.id;
    if (!latest.has(lineage)) latest.set(lineage, run);
  }
  return [...latest.values()];
}

/** Latest proposal that has not been explicitly superseded, one per lineage. */
export function currentProposals(runs: RunSummary[]): RunSummary[] {
  const proposals = runs.filter((run) => {
    const status = proposalStatus(run);
    return status !== "superseded" && DRAFTED.includes(status);
  });
  const latest = new Map<string, RunSummary>();
  for (const run of [...proposals].sort(createdAtOrder)) {
    const lineage = run.lineage_id || run.id;
    if (!latest.has(lineage)) latest.set(lineage, run);
  }
  return [...latest.values()];
}

/** Runs that need the owner, most urgent first. A proposal waiting for a decision comes before a stopped run. */
export function attention(runs: RunSummary[]): Attention[] {
  const items: (Attention & { rank: number })[] = [];
  for (const run of runs) {
    if (run.approval_status === "superseded") continue;
    const status = run.status;
    const questions = run.open_questions ?? 0;
    const asks = questions ? `${questions} open question${questions === 1 ? "" : "s"}` : "";
    if (status === "awaiting_approval") items.push({ run, rank: 0, action: "Review proposal", href: `/runs/${run.id}/review`, detail: asks });
    else if (status === "blocked" || status === "failed") items.push({ run, rank: 1, action: "See why it stopped", href: `/runs/${run.id}`, detail: asks });
    else if (status === "needs_revision") items.push({ run, rank: 2, action: "Rework the proposal", href: `/runs/${run.id}`, detail: asks });
  }
  return items.sort((a, b) => a.rank - b.rank).map(({ rank: _rank, ...item }) => item);
}

/** Amounts per currency, because a market sets the currency and they must not be added together. */
export function amounts(runs: RunSummary[]): string {
  const total = new Map<string, number>();
  for (const run of runs) {
    if (run.total_price) total.set(run.currency ?? "EUR", (total.get(run.currency ?? "EUR") ?? 0) + Number(run.total_price));
  }
  if (!total.size) return "–";
  return [...total].map(([currency, sum]) => `${currency} ${Math.round(sum).toLocaleString("en")}`).join(" · ");
}

export type Stage = { label: string; count: number; value: string };

/** Current runs, current proposals, and current approvals. */
export function funnel(runs: RunSummary[]): Stage[] {
  const drafted = currentProposals(runs);
  const approved = drafted.filter((run) => proposalStatus(run) === "approved");
  return [
    { label: "Current runs", count: currentRuns(runs).length, value: "" },
    { label: "Proposals drafted", count: drafted.length, value: amounts(drafted) },
    { label: "Approved", count: approved.length, value: amounts(approved) },
  ];
}

export type Health = { green: number; yellow: number; red: number };

export function marginHealth(runs: RunSummary[]): Health {
  const health: Health = { green: 0, yellow: 0, red: 0 };
  for (const run of currentProposals(runs)) if (run.margin_status === "green" || run.margin_status === "yellow" || run.margin_status === "red") health[run.margin_status] += 1;
  return health;
}

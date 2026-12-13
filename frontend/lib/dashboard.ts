import type { RunSummary } from "@/lib/api";

export type Attention = { run: RunSummary; action: string; href: string; detail: string };

const DRAFTED = ["awaiting_approval", "approved", "needs_revision"];

/** Runs that need the owner, most urgent first. A proposal waiting for a decision comes before a stopped run. */
export function attention(runs: RunSummary[]): Attention[] {
  const items: (Attention & { rank: number })[] = [];
  for (const run of runs) {
    const questions = run.open_questions ?? 0;
    const asks = questions ? `${questions} open question${questions === 1 ? "" : "s"}` : "";
    if (run.status === "awaiting_approval") items.push({ run, rank: 0, action: "Review proposal", href: `/runs/${run.id}/review`, detail: asks });
    else if (run.status === "blocked" || run.status === "failed") items.push({ run, rank: 1, action: "See why it stopped", href: `/runs/${run.id}`, detail: asks });
    else if (run.status === "needs_revision") items.push({ run, rank: 2, action: "Rework the proposal", href: `/runs/${run.id}`, detail: asks });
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

/** Runs started, proposals drafted, and proposals approved. */
export function funnel(runs: RunSummary[]): Stage[] {
  const drafted = runs.filter((run) => DRAFTED.includes(run.status));
  const approved = runs.filter((run) => run.status === "approved");
  return [
    { label: "Runs started", count: runs.length, value: "" },
    { label: "Proposals drafted", count: drafted.length, value: amounts(drafted) },
    { label: "Approved", count: approved.length, value: amounts(approved) },
  ];
}

export type Health = { green: number; yellow: number; red: number };

export function marginHealth(runs: RunSummary[]): Health {
  const health: Health = { green: 0, yellow: 0, red: 0 };
  for (const run of runs) if (run.margin_status === "green" || run.margin_status === "yellow" || run.margin_status === "red") health[run.margin_status] += 1;
  return health;
}

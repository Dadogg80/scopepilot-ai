import type { LineageEntry, RunSummary } from "@/lib/api";

export function projectNavigationGroups(runs: RunSummary[]): RunSummary[][] {
  const groups = new Map<string, RunSummary[]>();
  const sorted = [...runs].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id.localeCompare(a.id));
  for (const run of sorted) {
    if ((run.visibility ?? "active") !== "active") continue;
    const key = run.lineage_id || run.id;
    const group = groups.get(key);
    if (group) group.push(run);
    else groups.set(key, [run]);
  }
  return [...groups.values()];
}

const labels: Record<string, string> = {
  awaiting_approval: "Awaiting approval", needs_revision: "Changes requested",
  superseded: "Replaced", queued: "Queued", running: "Running",
  blocked: "Blocked", failed: "Failed", approved: "Approved",
  completed: "Completed", succeeded: "Completed",
};

export function versionStatusLabel(status: string): string {
  return Object.hasOwn(labels, status) ? labels[status] : status.replaceAll("_", " ");
}

export function historyStatus(entry: LineageEntry, history: LineageEntry[]): string {
  if (entry.approval_status) return entry.approval_status;
  // Provisional/failed children never close earlier work. Proposal decisions
  // remain authoritative: this label only describes historical executions.
  if (history.some((candidate) => candidate.parent_run_id === entry.id &&
    candidate.lineage_sequence > entry.lineage_sequence &&
    (candidate.approval_status === "awaiting_approval" || candidate.approval_status === "approved" ||
     candidate.approval_status === "needs_revision" || candidate.approval_status === "superseded"))) return "superseded";
  return entry.status;
}

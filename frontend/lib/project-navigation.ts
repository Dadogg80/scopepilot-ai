import type { LineageEntry, Run, RunSummary } from "@/lib/api";

const newestFirst = (a: RunSummary, b: RunSummary) =>
  Date.parse(b.created_at) - Date.parse(a.created_at) || b.id.localeCompare(a.id);

const lineage = (run: RunSummary) => run.lineage_id || run.id;

function projectLabel(run: Pick<RunSummary, "customer_name" | "project_name">): string | null {
  const normalize = (text: string) => text.normalize("NFC").trim().replace(/\s+/g, " ").toLowerCase();
  const customer = normalize(run.customer_name);
  const project = normalize(run.project_name);
  return customer && project ? JSON.stringify([customer, project]) : null;
}

/** Group matching legacy labels for presentation only. Never infer approval lineage from names. */
export function projectNavigationGroups(runs: RunSummary[]): RunSummary[][] {
  const groups = new Map<string, RunSummary[]>();
  const presentationKeys = new Map<string, string>();
  const sorted = runs.filter((run) => (run.visibility ?? "active") === "active").sort(newestFirst);
  for (const run of sorted) {
    const id = lineage(run);
    if (!presentationKeys.has(id)) presentationKeys.set(id, projectLabel(run) ?? id);
    const key = presentationKeys.get(id)!;
    const group = groups.get(key);
    if (group) group.push(run);
    else groups.set(key, [run]);
  }
  return [...groups.values()];
}

export function otherProjectSeries(run: Pick<Run, "id" | "lineage_id">, summaries: RunSummary[]): RunSummary[] {
  const selectedLineage = run.lineage_id || run.id;
  const group = projectNavigationGroups(summaries).find((items) => items.some((item) => lineage(item) === selectedLineage));
  return (group ?? []).filter((item) => lineage(item) !== selectedLineage);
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

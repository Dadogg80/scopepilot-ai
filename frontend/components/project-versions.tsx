import Link from "next/link";
import type { LineageEntry, RunSummary } from "@/lib/api";
import { shortDate } from "@/lib/format";
import { historyStatus, versionStatusLabel } from "@/lib/project-navigation";

export function ProjectVersions({ history, selectedId, otherRuns = [] }: {
  history: LineageEntry[]; selectedId: string; otherRuns?: RunSummary[];
}) {
  if (history.length < 2 && !otherRuns.length) return null;
  const versions = [...history].sort((a, b) => b.lineage_sequence - a.lineage_sequence ||
    Date.parse(b.created_at) - Date.parse(a.created_at) || b.id.localeCompare(a.id));
  const newest = versions[0].id;
  const visible = versions.slice(0, 4);
  const selected = versions.find((entry) => entry.id === selectedId);
  if (selected && !visible.some((entry) => entry.id === selectedId)) visible.push(selected);
  return (
    <section aria-labelledby="project-versions-heading" className="rounded-lg border border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="project-versions-heading" className="text-sm">Run versions</h2>
        <Link href={`/runs/${selectedId}/history`} className="flex min-h-11 items-center text-sm underline">All run history</Link>
      </div>
      <ul className="divide-y divide-line">
        {visible.map((entry) => (
          <li key={entry.id}>
            <Link href={`/runs/${entry.id}`} aria-current={entry.id === selectedId ? "page" : undefined}
              className="flex min-h-11 flex-wrap items-center justify-between gap-x-3 px-1 py-2 text-sm hover:underline">
              <span className={entry.id === selectedId ? "font-semibold" : ""}>
                {entry.proposal_version ? `Offer v${entry.proposal_version}` : `Run ${entry.lineage_sequence || entry.id.slice(0, 8)}`}
                {entry.id === newest && <span className="ml-2 text-xs text-muted">Latest</span>}
                {entry.id === selectedId && <span className="sr-only">, selected</span>}
              </span>
              <span className="text-muted">{versionStatusLabel(historyStatus(entry, history))} · <time dateTime={entry.created_at}>{shortDate(entry.created_at)}</time></span>
            </Link>
          </li>
        ))}
      </ul>
      <EarlierProjectRuns runs={otherRuns.slice(0, 2)} />
    </section>
  );
}


export function EarlierProjectRuns({ runs }: { runs: RunSummary[] }) {
  if (!runs.length) return null;
  return <div className="mt-2 border-t border-line pt-2">
    <h3 className="text-sm">Other runs for this project</h3>
    <ul className="divide-y divide-line">
      {runs.map((run) => <li key={run.id}>
        <Link href={`/runs/${run.id}`} className="flex min-h-11 flex-wrap items-center justify-between gap-x-3 px-1 py-2 text-sm hover:underline">
          <span>Run {run.id.slice(0, 8)}</span>
          <span className="text-muted">{versionStatusLabel(run.approval_status ?? run.status)} · <time dateTime={run.created_at}>{shortDate(run.created_at)}</time></span>
        </Link>
      </li>)}
    </ul>
  </div>;
}

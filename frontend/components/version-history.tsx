import Link from "next/link";
import type { LineageEntry } from "@/lib/api";
import { historyStatus, versionStatusLabel } from "@/lib/project-navigation";
import { shortDate } from "@/lib/format";

export function VersionHistory({
  history,
  currentRunId,
}: {
  history: LineageEntry[];
  currentRunId: string;
}) {
  return (
    <section aria-labelledby="version-history-title" className="card space-y-4">
      <div>
        <h2 id="version-history-title">Version history</h2>
        <p className="help">Older runs are preserved. A proposal is superseded only after its replacement has been produced.</p>
      </div>
      {!history.length ? (
        <p className="help">No version history is available for this run.</p>
      ) : (
        <ol aria-label="Proposal version history" className="space-y-3">
          {[...history].sort((a, b) => a.lineage_sequence - b.lineage_sequence).map((entry) => {
            const current = entry.id === currentRunId;
            return (
              <li key={entry.id}>
                <article className={`rounded-xl border p-4 ${current ? "border-accent" : "border-line"}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <strong>{entry.proposal_version ? `Version ${entry.proposal_version}` : "Run"}</strong>
                    <span className="text-sm text-muted">{versionStatusLabel(historyStatus(entry, history))}</span>
                    {current && <span className="text-sm font-semibold text-accent">Selected run</span>}
                    <time className="help ml-auto" dateTime={entry.created_at}>{shortDate(entry.created_at)}</time>
                  </div>
                  <p className="help mt-2">Run {entry.id.slice(0, 8)}</p>
                  {entry.parent_run_id && <p className="help">Based on run {entry.parent_run_id.slice(0, 8)}</p>}
                  {entry.supersedes_run_id && <p className="help">Replaces run {entry.supersedes_run_id.slice(0, 8)}</p>}
                  <Link
                    href={`/runs/${entry.id}`}
                    aria-current={current ? "true" : undefined}
                    className="mt-3 inline-block font-semibold text-accent underline underline-offset-2"
                  >
                    {current ? "Open this run" : "Open this version"}
                    <span className="sr-only">, run {entry.id.slice(0, 8)}</span>
                  </Link>
                </article>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

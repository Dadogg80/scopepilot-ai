"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EarlierProjectRuns } from "@/components/project-versions";
import { useWorkspaceRuns } from "@/components/sidebar";
import { otherProjectSeries } from "@/lib/project-navigation";
import { VersionHistory } from "@/components/version-history";
import { ErrorNote } from "@/components/ui";
import { api, type Run } from "@/lib/api";

export default function RunHistoryPage() {
  const { id } = useParams<{ id: string }>();
  const summaries = useWorkspaceRuns();
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setRun(null);
    setError("");
    api<Run>(`/runs/${encodeURIComponent(id)}`).then(
      (next) => {
        if (active) setRun(next);
      },
      (problem: Error) => {
        if (active) setError(problem.message);
      },
    );
    return () => {
      active = false;
    };
  }, [id]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!run) return <p role="status">Loading version history…</p>;

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Link href={`/runs/${run.id}`} className="underline">Back to current run</Link>
      <header>
        <h1>Version history</h1>
        <p className="help">{run.customer_name || `Run ${run.id.slice(0, 8)}`}{run.project_name ? ` · ${run.project_name}` : ""}</p>
      </header>
      <VersionHistory history={run.lineage_history ?? []} currentRunId={run.id} />
      <EarlierProjectRuns runs={otherProjectSeries(run, summaries)} />
    </div>
  );
}

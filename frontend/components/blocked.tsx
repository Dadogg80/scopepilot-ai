"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import type { Run } from "@/lib/api";
import { groupReasons, HINTS } from "@/lib/blocking";

/** Why a run stopped, in one line per distinct reason, and what the owner can do about it. */
export function BlockedPanel({ run, onRetry }: { run: Run; onRetry: (transcript?: string) => Promise<void> }) {
  const groups = groupReasons(run.result?.blocking_reasons ?? []);
  const sources = [...new Set(groups.map((g) => g.source))];
  const original = run.transcript ?? "";
  const [text, setText] = useState(original);
  const [busy, setBusy] = useState(false);

  async function again(transcript?: string) {
    setBusy(true);
    try {
      await onRetry(transcript);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="stopped" className="card space-y-4 !border-bad">
      <h2 id="stopped">{run.status === "failed" ? "This run failed" : "This run was stopped before a proposal"}</h2>
      {run.error && <ErrorNote>{run.error}</ErrorNote>}
      {!!groups.length && (
        <ul role="alert" className="space-y-2">
          {groups.map((g) => (
            <li key={`${g.source}|${g.text}`} className="rounded-md bg-bad-bg px-4 py-3 text-bad">
              <span className="mr-2 rounded-full bg-bad px-2 py-0.5 text-xs font-semibold text-white dark:text-[#43121c]">{g.source}</span>
              {g.text}
              {g.count > 1 && <span className="ml-2 font-semibold tabular-nums">×{g.count}</span>}
            </li>
          ))}
        </ul>
      )}
      {sources.map((source) => <p key={source} className="help"><strong>{source}:</strong> {HINTS[source]}</p>)}
      <div className="flex flex-wrap items-center gap-3">
        <button disabled={busy} onClick={() => again()}>Run again with the same input</button>
      </div>
      {original && (
        <details>
          <summary className="font-semibold text-accent">Edit the transcript and run again</summary>
          <div className="mt-3 space-y-3">
            <textarea aria-label="Transcript" rows={10} className="w-full" value={text} onChange={(e) => setText(e.target.value)} />
            <button disabled={busy || !text.trim() || text.trim() === original.trim()} onClick={() => again(text)}>Run again with my changes</button>
            <p className="help">This starts a new run. The stopped one is kept.</p>
          </div>
        </details>
      )}
    </section>
  );
}

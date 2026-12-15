"use client";

import { useEffect, useRef, useState } from "react";
import { ErrorNote } from "@/components/ui";
import type { BlockingIssue, Run, TranscriptOccurrence } from "@/lib/api";
import { groupReasons, HINTS } from "@/lib/blocking";

type LocatedOccurrence = {
  key: string;
  source: string;
  message: string;
  start: number;
  end: number;
  text: string;
  status: "unchanged" | "replaced" | "removed";
};

function isValidOccurrence(occurrence: TranscriptOccurrence, transcript: string): boolean {
  return Number.isInteger(occurrence.start_utf16)
    && Number.isInteger(occurrence.end_utf16)
    && occurrence.start_utf16 >= 0
    && occurrence.end_utf16 > occurrence.start_utf16
    && occurrence.end_utf16 <= transcript.length
    && typeof occurrence.text === "string"
    && transcript.slice(occurrence.start_utf16, occurrence.end_utf16) === occurrence.text;
}

/**
 * Use only contract-provided spans and excerpts. Legacy reason strings cannot establish
 * transcript positions; any missing, stale or overlapping span disables location editing.
 */
function locateOccurrences(issues: BlockingIssue[], transcript: string): LocatedOccurrence[] {
  const found: LocatedOccurrence[] = [];

  issues.forEach((issue, issueIndex) => {
    if (!issue || typeof issue.code !== "string" || typeof issue.source !== "string"
      || typeof issue.message !== "string" || !Array.isArray(issue.occurrences)) return;

    issue.occurrences.forEach((occurrence, occurrenceIndex) => {
      if (!occurrence || !isValidOccurrence(occurrence, transcript)) return;
      found.push({
        key: `${issueIndex}-${occurrenceIndex}`,
        source: issue.source,
        message: issue.message,
        start: occurrence.start_utf16,
        end: occurrence.end_utf16,
        text: occurrence.text,
        status: "unchanged",
      });
    });
  });

  found.sort((left, right) => left.start - right.start || left.end - right.end);
  if (found.some((item, index) => index > 0 && item.start < found[index - 1].end)) return [];
  return found;
}

function renderTranscript(
  transcript: string,
  occurrences: LocatedOccurrence[],
  selectedIndex: number,
  selectedMarkRef: React.RefObject<HTMLElement | null>,
) {
  const active = occurrences
    .map((occurrence, index) => ({ occurrence, index }))
    .filter(({ occurrence }) => occurrence.end > occurrence.start)
    .sort((left, right) => left.occurrence.start - right.occurrence.start);
  const parts: React.ReactNode[] = [];
  let cursor = 0;

  active.forEach(({ occurrence, index }) => {
    if (occurrence.start < cursor) return;
    if (occurrence.start > cursor) parts.push(transcript.slice(cursor, occurrence.start));
    parts.push(
      <mark
        key={occurrence.key}
        ref={index === selectedIndex ? selectedMarkRef : undefined}
        aria-current={index === selectedIndex ? "true" : undefined}
        aria-label={`Reported transcript occurrence ${index + 1} of ${occurrences.length}`}
        tabIndex={index === selectedIndex ? 0 : -1}
        className={index === selectedIndex ? "rounded bg-warn-bg px-0.5 ring-2 ring-warn" : "rounded bg-warn-bg px-0.5"}
      >
        {transcript.slice(occurrence.start, occurrence.end)}
      </mark>,
    );
    cursor = occurrence.end;
  });

  if (cursor < transcript.length) parts.push(transcript.slice(cursor));
  return parts;
}

/** Why a run stopped, with only explicit, occurrence-specific transcript edits. */
export function BlockedPanel({ run, onRetry, onRevalidate }: {
  run: Run;
  onRetry: (transcript?: string) => Promise<void>;
  onRevalidate?: () => Promise<void>;
}) {
  const groups = groupReasons(run.result?.blocking_reasons ?? []);
  const sources = [...new Set(groups.map((group) => group.source))];
  const rebuild = run.can_rebuild_scope_proposal || run.can_rebuild_public_proposal;
  const original = run.transcript ?? "";
  const initialOccurrences = locateOccurrences(run.result?.blocking_issues ?? [], original);
  const [text, setText] = useState(original);
  const [occurrences, setOccurrences] = useState(initialOccurrences);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [replacement, setReplacement] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const selectedMarkRef = useRef<HTMLElement>(null);
  const selected = occurrences[selectedIndex];
  const changed = text !== original;

  useEffect(() => {
    const mark = selectedMarkRef.current;
    if (!mark) return;
    mark.scrollIntoView?.({ behavior: "auto", block: "center", inline: "nearest" });
    mark.focus({ preventScroll: true });
  }, [selectedIndex, occurrences, text]);

  async function again(transcript?: string) {
    setBusy(true);
    setActionError("");
    try {
      await onRetry(transcript);
    } catch {
      setActionError("We couldn't start a new run. Your original transcript is unchanged; please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function recheck() {
    if (!onRevalidate) return;
    setBusy(true);
    setActionError("");
    try {
      await onRevalidate();
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Couldn't recheck the saved proposal.");
    } finally {
      setBusy(false);
    }
  }

  function applyReplacement() {
    if (!selected || !replacement.trim()) return;
    const value = replacement;
    const delta = value.length - (selected.end - selected.start);
    setText((current) => current.slice(0, selected.start) + value + current.slice(selected.end));
    setOccurrences((current) => current.map((occurrence, index) => {
      if (index === selectedIndex) {
        return { ...occurrence, end: occurrence.start + value.length, text: value, status: "replaced" };
      }
      if (occurrence.start >= selected.end) {
        return { ...occurrence, start: occurrence.start + delta, end: occurrence.end + delta };
      }
      return occurrence;
    }));
    setReplacement("");
  }

  function removeOccurrence() {
    if (!selected) return;
    const removedLength = selected.end - selected.start;
    setText((current) => current.slice(0, selected.start) + current.slice(selected.end));
    setOccurrences((current) => current.map((occurrence, index) => {
      if (index === selectedIndex) {
        return { ...occurrence, end: occurrence.start, text: "", status: "removed" };
      }
      if (occurrence.start >= selected.end) {
        return { ...occurrence, start: occurrence.start - removedLength, end: occurrence.end - removedLength };
      }
      return occurrence;
    }));
    setReplacement("");
  }

  const hasLocatedIssues = occurrences.length > 0;
  const hasInternalError = Boolean(run.error);
  const missingEstimateCoverage = run.error === "Estimation repair left in-scope requirements without a work item.";
  const hasCatalogError = run.error === "Estimation referenced a component outside the approved catalog.";

  return (
    <section aria-labelledby="stopped" className="card space-y-4 !border-bad">
      <h2 id="stopped">{hasInternalError ? "An internal error stopped this run" : run.status === "failed" ? "This run failed" : "This run was stopped before a proposal"}</h2>
      {hasInternalError && (
        <ErrorNote>
          {hasCatalogError
            ? "Estimation could not match a reusable component to the approved catalog. No plan or price was produced. Your transcript is unchanged. Retry, or ask the project owner to review the component catalog if it happens again."
            : missingEstimateCoverage
              ? "The corrected estimate still does not cover all required work. No plan or price was produced. Review the scope and component mapping before retrying. Your transcript is unchanged."
              : "An internal processing error prevented this run from completing. The original transcript has not been changed. Try again, and contact support if the problem continues."}
        </ErrorNote>
      )}
      {!!groups.length && (
        <ul className="space-y-2">
          {groups.map((group) => (
            <li key={`${group.source}|${group.text}`} className="rounded-md bg-bad-bg px-4 py-3 text-bad">
              <span className="mr-2 rounded-full bg-bad px-2 py-0.5 text-xs font-semibold text-white dark:text-[#43121c]">{group.source}</span>
              {group.text}
              {group.count > 1 && <span className="ml-2 font-semibold tabular-nums">×{group.count}</span>}
            </li>
          ))}
        </ul>
      )}
      {sources.map((source) => <p key={source} className="help"><strong>{source}:</strong> {source === "Proposal" && rebuild ? "The estimate is saved. The draft wording was blocked; rebuild it without changing the transcript or running the agents again." : HINTS[source]}</p>)}
      <div className="flex flex-wrap items-center gap-3">
        {run.can_revalidate_proposal && onRevalidate &&
          <button disabled={busy} onClick={recheck}>{rebuild ? "Rebuild draft from saved estimate" : "Recheck saved proposal"}</button>}
        <button disabled={busy} onClick={() => again()}>Run again with the same input</button>
      </div>
      {run.can_revalidate_proposal && onRevalidate &&
        <p className="help">{run.can_rebuild_scope_proposal ? "Uses the approved wording and confirmed addition with the saved estimate. No agents run, and nothing is approved or sent." : run.can_rebuild_public_proposal ? "Uses the saved scope and price, not the rejected text. The new draft still has to pass the same disclosure check. Nothing is approved or sent." : "Rechecks only the saved draft. No agents run, and nothing is approved or sent."}</p>}

      {original && (
        <section aria-labelledby="transcript-issues" className="space-y-3">
          <div>
            <h3 id="transcript-issues" className="font-semibold">Transcript review</h3>
            <p className="help">The original transcript is preserved. No text changes unless you choose Replace or Remove below.</p>
          </div>

          {hasLocatedIssues ? (
            <>
              <div aria-label="Transcript with reported locations" className="max-h-80 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-paper p-4">
                {renderTranscript(text, occurrences, selectedIndex, selectedMarkRef)}
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <button className="secondary" disabled={selectedIndex <= 0} onClick={() => setSelectedIndex((index) => Math.max(0, index - 1))}>Previous occurrence</button>
                <span aria-live="polite" className="help">Occurrence {selectedIndex + 1} of {occurrences.length}</span>
                <button className="secondary" disabled={selectedIndex >= occurrences.length - 1} onClick={() => setSelectedIndex((index) => Math.min(occurrences.length - 1, index + 1))}>Next occurrence</button>
              </div>
              {selected && (
                <div className="space-y-3 rounded-lg border border-line p-4">
                  <p className="help"><strong>Possible transcript match only — this does not prove that the matched text caused the block.</strong></p>
                  <p><strong>{selected.source}:</strong> {selected.message}</p>
                  <p className="help">
                    {selected.status === "removed" ? "This occurrence was removed from your draft."
                      : selected.status === "replaced" ? "This occurrence was replaced in your draft."
                        : "Choose what to do with this exact occurrence."}
                  </p>
                  {selected.status === "unchanged" && (
                    <div className="space-y-3">
                      <label className="block">
                        Replace this occurrence with
                        <input
                          aria-label={`Replacement for occurrence ${selectedIndex + 1}`}
                          className="mt-1 w-full"
                          value={replacement}
                          onChange={(event) => setReplacement(event.target.value)}
                        />
                      </label>
                      <div className="flex flex-wrap gap-3">
                        <button className="secondary" disabled={busy || !replacement.trim()} onClick={applyReplacement}>Replace this occurrence</button>
                        <button className="danger" disabled={busy} onClick={removeOccurrence}>Remove this occurrence</button>
                      </div>
                    </div>
                  )}
                </div>
              )}
              <button disabled={busy || !changed} onClick={() => again(text)}>Run again with my changes</button>
            </>
          ) : (
            <div className="space-y-3">
              <p className="help">
                No validated transcript location was supplied for these results. You can review and edit the full transcript yourself; no offending text or position is inferred from blocker messages.
              </p>
              <label htmlFor="transcript-editor" className="block font-semibold">Transcript</label>
              <textarea
                id="transcript-editor"
                aria-label="Transcript"
                rows={10}
                className="w-full"
                value={text}
                onChange={(event) => setText(event.target.value)}
              />
              <button disabled={busy || !changed} onClick={() => again(text)}>Run again with my changes</button>
            </div>
          )}
        </section>
      )}
      {actionError && <ErrorNote>{actionError}</ErrorNote>}
      <p className="help">Starting another run keeps this stopped run and its original transcript.</p>
    </section>
  );
}

"use client";

import { useState } from "react";
import type { Clarification, ClarificationAnswer, Run } from "@/lib/api";
import type { RetryDeferral, RetryReopening } from "@/lib/retry-key-store";
import { customerEmail } from "@/lib/questions";
import { Chip } from "@/components/ui";

function clarificationsFor(run: Run): Clarification[] {
  if (run.clarifications) return run.clarifications;
  const questions = run.result?.scope_requirements?.open_questions
    ?? run.result?.meeting_intelligence?.open_questions
    ?? [];
  return questions.map((item) => ({
    id: item.id,
    question: item.text,
    category: "other",
    priority: "important",
    materiality: "material",
    status: "open",
    originating_agent: "Scope & Requirements",
    originating_run_id: run.id,
    created_at: "",
  }));
}

/** Owner-facing clarification ledger, with history and one batched revision submission. */
export function OpenQuestions({ run, onRerun }: {
  run: Run;
  onRerun: (
    answers: ClarificationAnswer[],
    reopenings: RetryReopening[],
    deferrals: RetryDeferral[],
  ) => Promise<void>;
}) {
  const questions = clarificationsFor(run);
  const open = questions.filter((item) => item.status === "open" || item.status === "reopened");
  const historical = questions.filter((item) => item.status !== "open" && item.status !== "reopened");
  const assumptions = run.result?.scope_requirements?.assumptions ?? [];
  const [answers, setAnswers] = useState<Record<string, string>>(() =>
    Object.fromEntries(open.map((item) => [item.id, item.customer_answer ?? ""])),
  );
  const [completeAnswers, setCompleteAnswers] = useState<Record<string, boolean>>({});
  const [reopenSelected, setReopenSelected] = useState<Record<string, boolean>>({});
  const [reopenReasons, setReopenReasons] = useState<Record<string, string>>({});
  const [reopenEvidence, setReopenEvidence] = useState<Record<string, string>>({});
  const [blockingAssessments, setBlockingAssessments] = useState<Record<string, "" | "blocking" | "non_blocking">>({});
  const [deferSelected, setDeferSelected] = useState<Record<string, boolean>>({});
  const [deferReasons, setDeferReasons] = useState<Record<string, string>>({});
  const [copied, setCopied] = useState<"" | "yes" | "no">("");
  const [busy, setBusy] = useState(false);
  if (!questions.length && !assumptions.length) return null;

  const selectedReopenings = historical.filter((item) => reopenSelected[item.id]);
  const selectedDeferrals = open.filter((item) => deferSelected[item.id]);
  const pendingAnswers = [
    ...open,
    ...selectedReopenings,
  ]
    .map((item) => ({
      clarification_id: item.id,
      answer: answers[item.id] ?? "",
      complete: completeAnswers[item.id] === true,
    }))
    .filter((item) => item.answer.trim());
  const pendingReopenings = selectedReopenings
    .map((item) => {
      const blocking = blockingAssessments[item.id];
      return {
        clarification_id: item.id,
        reason: reopenReasons[item.id]?.trim() ?? "",
        evidence: reopenEvidence[item.id]?.trim() ?? "",
        ...(blocking ? { blocking: blocking === "blocking" } : {}),
      };
    })
    .filter((item) => {
      const source = historical.find((entry) => entry.id === item.clarification_id);
      return !!item.reason && (source?.status !== "resolved" || !!item.evidence || item.blocking !== undefined && item.blocking !== source.blocking);
    });
  const pendingDeferrals = selectedDeferrals
    .map((item) => ({
      clarification_id: item.id,
      reason: deferReasons[item.id]?.trim() ?? "",
    }))
    .filter((item) => !!item.reason && !pendingAnswers.some((answer) => answer.clarification_id === item.clarification_id));

  async function copy() {
    try {
      await navigator.clipboard.writeText(customerEmail(run.project_name ?? "", open.map((item) => item.question)));
      setCopied("yes");
    } catch {
      setCopied("no");
    }
  }

  const progress = run.clarification_progress;
  const blocking = open.filter((item) => item.priority === "blocking").length;
  const nonBlocking = open.length - blocking;

  return (
    <section aria-labelledby="clarification-overview" className="card space-y-5">
      <header className="space-y-2">
        <h2 id="clarification-overview">Clarification overview</h2>
        <p className="help">
          Revision {progress?.round ?? Math.max(0, (run.lineage_history?.length ?? 1) - 1)} · {open.length} open · {blocking} blocking · {nonBlocking} non-blocking
        </p>
        {progress?.escalate_to_owner && (
          <p role="status" className="rounded-lg bg-warn-bg p-3 text-warn">
            Clarification has stalled without measurable progress. Review the history and decide how to proceed; no proposal is automatically approved.
          </p>
        )}
      </header>

      {open.length > 0 ? (
        <section aria-labelledby="open-clarifications" className="space-y-4">
          <div>
            <h3 id="open-clarifications" className="font-semibold">Open questions <span className="help">({open.length})</span></h3>
            <p className="help">Submit all available customer answers together. Unanswered or non-critical items remain visible and are never filled in by the system.</p>
          </div>
          <ul className="space-y-4">
            {open.map((item) => (
              <li key={item.id} className="rounded-xl border border-line p-4">
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <Chip status={item.priority} />
                  <Chip status={item.status} />
                  <span className="help">{item.category.replaceAll("_", " ")}</span>
                  {item.introduced_in_revision === progress?.round && <span className="text-sm font-semibold text-accent">New this revision</span>}
                </div>
                <label className="block font-medium" htmlFor={`answer-${item.id}`}>{item.question}</label>
                {item.new_reason && <p className="help mt-1">Why it was raised: {item.new_reason}</p>}
                {item.reopening_justification && <p className="help mt-1">Why it was reopened: {item.reopening_justification}</p>}
                {item.evidence?.length ? <p className="help mt-1">Evidence: {item.evidence.join(" · ")}</p> : null}
                {item.sources?.length ? (
                  <p className="help mt-1">
                    Sources: {item.sources.map((source, index) => (
                      `${source.agent} (${source.agent_id}${source.source_item_ids?.length ? `; ${source.source_item_ids.join(", ")}` : ""})`
                    )).join(" · ")}
                  </p>
                ) : null}
                <textarea
                  id={`answer-${item.id}`}
                  rows={3}
                  className="mt-2 w-full"
                  value={answers[item.id] ?? ""}
                  onChange={(event) => {
                    setAnswers({ ...answers, [item.id]: event.target.value });
                    setCompleteAnswers({ ...completeAnswers, [item.id]: false });
                  }}
                  placeholder="Enter the customer's exact answer, or leave this question open"
                />
                <label className="mt-2 flex items-start gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={completeAnswers[item.id] ?? false}
                    onChange={(event) => setCompleteAnswers({ ...completeAnswers, [item.id]: event.target.checked })}
                  />
                  <span>I confirm the customer has fully answered this question.</span>
                </label>
                <label className="mt-2 flex items-start gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={deferSelected[item.id] ?? false}
                    onChange={(event) => setDeferSelected({ ...deferSelected, [item.id]: event.target.checked })}
                  />
                  <span>Defer this question with a reason (it remains unresolved)</span>
                </label>
                {deferSelected[item.id] && (
                  <label className="mt-2 block text-sm" htmlFor={`defer-reason-${item.id}`}>
                    Deferral reason
                    <textarea
                      id={`defer-reason-${item.id}`}
                      rows={2}
                      className="mt-1 w-full"
                      value={deferReasons[item.id] ?? ""}
                      onChange={(event) => setDeferReasons({ ...deferReasons, [item.id]: event.target.value })}
                    />
                  </label>
                )}
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-3">
            <button className="secondary" disabled={!open.length} onClick={copy}>Copy open questions as customer email</button>
            <button
              type="button"
              disabled={
                busy
                || (!pendingAnswers.length && !pendingReopenings.length && !pendingDeferrals.length)
                || pendingReopenings.length !== selectedReopenings.length
                || pendingDeferrals.length !== selectedDeferrals.length
              }
              onClick={() => {
              const payload = pendingAnswers.map((item) => ({ ...item, answer: item.answer.trim() }));
              setBusy(true);
              void onRerun(payload, pendingReopenings, pendingDeferrals).finally(() => setBusy(false));
            }}>
              {busy ? "Starting revision…" : `Submit ${pendingAnswers.length} answer${pendingAnswers.length === 1 ? "" : "s"}, ${pendingReopenings.length} reopening${pendingReopenings.length === 1 ? "" : "s"}, and ${pendingDeferrals.length} deferral${pendingDeferrals.length === 1 ? "" : "s"} and revise`}
            </button>
            <span role="status" className="help">{copied === "yes" ? "Copied." : copied === "no" ? "Copy failed." : ""}</span>
          </div>
          <p className="help">Answers are stored separately from the original meeting transcript and passed as structured revision context.</p>
        </section>
      ) : (
        <p className="rounded-lg bg-ok-bg p-3 text-ok">No open clarification questions.</p>
      )}

      {!!historical.length && (
        <details className="rounded-xl border border-line p-4">
          <summary className="font-semibold">Answered, resolved and deferred history ({historical.length})</summary>
          <ul className="mt-4 space-y-3">
            {historical.map((item) => (
              <li key={item.id} className="border-t border-line pt-3">
                <div className="flex flex-wrap items-center gap-2"><Chip status={item.status} /><Chip status={item.priority} /></div>
                <p className="mt-1">{item.question}</p>
                {item.customer_answer && <p className="help mt-1"><strong>Customer answer:</strong> {item.customer_answer}</p>}
                {item.resolution_reason && <p className="help mt-1"><strong>Resolution:</strong> {item.resolution_reason}</p>}
                {item.reopening_justification && <p className="help mt-1"><strong>Reopening reason:</strong> {item.reopening_justification}</p>}
                {!!item.answer_history?.length && (
                  <ul className="help mt-2 space-y-1">
                    {item.answer_history.map((entry, index) => (
                      <li key={`${entry.run_id}-${index}`}>Revision answer: {entry.answer}{entry.changed ? " (changed; owner review required)" : ""}</li>
                    ))}
                  </ul>
                )}
                {!!item.events?.length && (
                  <details className="mt-2">
                    <summary className="help cursor-pointer">Lifecycle events ({item.events.length})</summary>
                    <ul className="help mt-2 space-y-1">
                      {item.events.map((event, index) => (
                        <li key={`${event.run_id}-${event.at}-${index}`}>
                          {event.kind.replaceAll("_", " ")} · revision {event.revision ?? "unknown"} · {event.agent} · {event.at}
                          {event.reason ? ` — ${event.reason}` : ""}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
                {(item.status === "resolved" || item.status === "deferred") && (
                  <div className="mt-3 space-y-2">
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={reopenSelected[item.id] ?? false}
                        onChange={(event) => setReopenSelected({ ...reopenSelected, [item.id]: event.target.checked })}
                      />
                      <span>Reopen this clarification for new evidence or a changed assessment</span>
                    </label>
                    {reopenSelected[item.id] && (
                      <div className="space-y-2">
                        <label className="block text-sm" htmlFor={`reopen-reason-${item.id}`}>Why should it be reopened?</label>
                        <textarea
                          id={`reopen-reason-${item.id}`}
                          rows={2}
                          className="w-full"
                          value={reopenReasons[item.id] ?? ""}
                          onChange={(event) => setReopenReasons({ ...reopenReasons, [item.id]: event.target.value })}
                        />
                        {item.status === "resolved" && (
                          <>
                            <label className="block text-sm" htmlFor={`reopen-evidence-${item.id}`}>New evidence (required unless the blocking assessment changes)</label>
                            <textarea
                              id={`reopen-evidence-${item.id}`}
                              rows={2}
                              className="w-full"
                              value={reopenEvidence[item.id] ?? ""}
                              onChange={(event) => setReopenEvidence({ ...reopenEvidence, [item.id]: event.target.value })}
                            />
                            <label className="block text-sm" htmlFor={`blocking-${item.id}`}>Updated materiality</label>
                            <select
                              id={`blocking-${item.id}`}
                              className="w-full"
                              value={blockingAssessments[item.id] ?? ""}
                              onChange={(event) => setBlockingAssessments({
                                ...blockingAssessments,
                                [item.id]: event.target.value as "" | "blocking" | "non_blocking",
                              })}
                            >
                              <option value="">No changed assessment</option>
                              <option value="blocking">Blocking / material</option>
                              <option value="non_blocking">Non-blocking / non-critical</option>
                            </select>
                          </>
                        )}
                        <label className="block text-sm" htmlFor={`reopen-answer-${item.id}`}>
                          Customer answer (optional; kept separate from the transcript)
                        </label>
                        <textarea
                          id={`reopen-answer-${item.id}`}
                          rows={2}
                          className="w-full"
                          value={answers[item.id] ?? ""}
                          onChange={(event) => {
                            setAnswers({ ...answers, [item.id]: event.target.value });
                            setCompleteAnswers({ ...completeAnswers, [item.id]: false });
                          }}
                        />
                        <label className="flex items-start gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={completeAnswers[item.id] ?? false}
                            onChange={(event) => setCompleteAnswers({ ...completeAnswers, [item.id]: event.target.checked })}
                          />
                          <span>I confirm the customer has fully answered this question.</span>
                        </label>
                      </div>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}

      {!!assumptions.length && (
        <section aria-labelledby="assumptions-title" className="space-y-2">
          <h3 id="assumptions-title" className="font-semibold">Documented assumptions</h3>
          <ul className="list-disc space-y-1 pl-5">
            {assumptions.map((item) => <li key={item.id}>{item.text}{item.requires_approval ? " — owner approval required" : ""}</li>)}
          </ul>
        </section>
      )}
    </section>
  );
}

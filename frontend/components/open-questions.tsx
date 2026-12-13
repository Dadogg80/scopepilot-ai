"use client";

import { useState } from "react";
import type { Run } from "@/lib/api";
import { customerEmail, withAnswers } from "@/lib/questions";

/** Unanswered questions from the scope, with a draft email and a way to rerun with the answers. */
export function OpenQuestions({ run, onRerun }: { run: Run; onRerun: (transcript: string) => Promise<void> }) {
  const questions = run.result?.scope_requirements?.open_questions ?? run.result?.meeting_intelligence?.open_questions ?? [];
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [copied, setCopied] = useState<"" | "yes" | "no">("");
  const [busy, setBusy] = useState(false);
  if (!questions.length) return null;

  const answered = questions.map((q) => ({ question: q.text, answer: answers[q.id] ?? "" }));
  const some = answered.some((item) => item.answer.trim());

  async function copy() {
    try {
      await navigator.clipboard.writeText(customerEmail(run.project_name ?? "", questions.map((q) => q.text)));
      setCopied("yes");
    } catch {
      setCopied("no");
    }
  }

  async function rerun() {
    setBusy(true);
    try {
      await onRerun(withAnswers(run.transcript ?? "", answered));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="open-questions" className="card space-y-4">
      <div>
        <h2 id="open-questions">Questions for the customer <span className="help">({questions.length})</span></h2>
        <p className="help">These could change scope, hours or price. Ask the customer, type the answers here and run again, or copy the questions into an email.</p>
      </div>
      <ul className="space-y-3">
        {questions.map((q) => (
          <li key={q.id}>
            <label className="block">
              {q.text}
              <textarea rows={2} className="mt-1 w-full" value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
            </label>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-3">
        <button className="secondary" onClick={copy}>Copy as customer email</button>
        <button disabled={busy || !some || !run.transcript} onClick={rerun}>Run again with the answers</button>
        <span role="status" className="help">{copied === "yes" ? "Copied." : copied === "no" ? "Copy failed." : ""}</span>
      </div>
      <p className="help">Running again starts a new run. This one is kept.</p>
    </section>
  );
}

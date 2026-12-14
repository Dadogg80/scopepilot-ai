"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { api, json } from "@/lib/api";
import { download } from "@/lib/download";

const TERMS = [["Resent", "Resend"], ["Postgres SQL", "PostgreSQL"]] as const;
type Term = (typeof TERMS)[number][0];
type Message = { role: "user" | "assistant"; text: string };
type Preview = { preview_id: string; changes: { location: string; before: string; after: string }[] };
type ScopePreview = { preview_id: string; base_version: string; requirement: { id: string; text: string } };
type Reply = { reply: string; impact: "wording" | "scope" | "discussion" };
type Checklist = { proposal_version: string; tasks: { source: string; title: string; acceptance: string }[] };

export function ProposalRevision({ id, approved, openRevision, openScopeRun }: {
  id: string;
  approved: boolean;
  openRevision: (runId: string) => void;
  openScopeRun?: (runId: string) => void;
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [scopeOpen, setScopeOpen] = useState(false);
  const [addition, setAddition] = useState("");
  const [scopePreview, setScopePreview] = useState<ScopePreview | null>(null);
  const [input, setInput] = useState("");
  const [impact, setImpact] = useState<Reply["impact"] | null>(null);
  const [terms, setTerms] = useState<Term[]>([]);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [checklist, setChecklist] = useState<Checklist | null>(null);

  async function action(call: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await call();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  function send(event: React.FormEvent) {
    event.preventDefault();
    const text = input.trim();
    if (busy || !text) return;
    const conversation: Message[] = [...messages.slice(-6), { role: "user", text }];
    setPreview(null);
    void action(async () => {
      const reply = await api<Reply>(`/runs/${id}/proposal-discussion`, json({
        messages: conversation.map((message) => ({ ...message, text: message.text.slice(0, 2000) })),
      }));
      setMessages([...conversation, { role: "assistant", text: reply.reply }]);
      setImpact(reply.impact);
      setInput("");
    });
  }

  function toggle(term: Term) {
    setPreview(null);
    setTerms((previous) => previous.includes(term) ? previous.filter((item) => item !== term) : [...previous, term]);
  }

  function previewCorrections() {
    setPreview(null);
    void action(async () => setPreview(await api<Preview>(`/runs/${id}/proposal-revision-preview`, json({ terms }))));
  }

  function save() {
    if (busy || !preview?.changes.length || impact === "scope") return;
    const preview_id = preview.preview_id;
    void action(async () => {
      const result = await api<{ run_id: string }>(`/runs/${id}/proposal-revision`, json({ terms, preview_id }));
      openRevision(result.run_id);
    });
  }

  function checklistFile() {
    if (!checklist) return;
    const sections = checklist.tasks.map((task) => `- [ ] ${task.title}\n  - Source: ${task.source}\n  - Acceptance: ${task.acceptance}`);
    download(`# Implementation checklist: approved proposal v${checklist.proposal_version}\n\n${sections.join("\n")}\n`, "implementation-checklist.md");
  }

  return (
    <section aria-label="Proposal revisions and handoff" className="space-y-4 no-print">
      <details className="card">
        <summary className="cursor-pointer font-semibold">Discuss changes</summary>
        <div className="mt-3 space-y-4">
          <p className="help">Discuss changes without editing the current version. The assistant has no approval or sending permissions. Do not enter passwords or private internal figures.</p>
          <ol aria-label="Revision conversation" aria-live="polite" className="space-y-2">
            {messages.map((message, index) => <li key={index} className="rounded-lg border border-line p-3">
              <strong>{message.role === "user" ? "You" : "Revision assistant"}</strong>
              <p className="whitespace-pre-wrap break-words">{message.text}</p>
            </li>)}
          </ol>
          <form onSubmit={send} className="space-y-2">
            <label className="block">Change or question<textarea className="mt-1 w-full" rows={3} value={input} maxLength={2000} onChange={(event) => setInput(event.target.value)} /></label>
            <button type="submit" disabled={busy || !input.trim()}>Discuss</button>
          </form>
          {impact === "scope" && <div role="status" className="space-y-2">
            <p>This may change scope, price, dates, or terms. Review scope and estimates first. No revision was created.</p>
            {approved && openScopeRun ? <button type="button" className="secondary" onClick={() => {
              setAddition([...messages].reverse().find((message) => message.role === "user")?.text.slice(0, 1200) ?? "");
              setScopePreview(null);
              setScopeOpen(true);
            }}>Prepare a scope addition</button> : <a href={`/runs/${id}#clarification-overview`} className="underline">Open scope clarifications</a>}
          </div>}
          {messages.length > 0 && <button type="button" className="secondary" disabled={busy}
            onClick={() => { setMessages([]); setImpact(null); setPreview(null); setError(""); }}>Start a fresh discussion</button>}
          <fieldset disabled={busy || impact === "scope"} className="space-y-2 rounded-lg border border-line p-3">
            <legend className="font-semibold">Safe wording fixes</legend>
            <p className="help">This first version corrects these names only. It does not change original scope, price or dates.</p>
            {TERMS.map(([from, to]) => <label key={from} className="flex min-h-11 items-center gap-2">
              <input type="checkbox" checked={terms.includes(from)} onChange={() => toggle(from)} />
              Replace {from} with {to}
            </label>)}
            <button type="button" disabled={!terms.length} onClick={previewCorrections}>Preview wording changes</button>
          </fieldset>
          {preview && <section aria-label="Proposed wording changes" className="space-y-2">
            {preview.changes.length ? <>
              <ul className="space-y-2">{preview.changes.map((change) => <li key={change.location}>
                <p><strong>{change.location}</strong></p>
                <p><strong>Before:</strong> {change.before}</p>
                <p><strong>After:</strong> {change.after}</p>
              </li>)}</ul>
              <button type="button" disabled={busy || impact === "scope"} onClick={save}>Save as new proposal draft</button>
            </> : <p role="status">No matching terms in the proposal.</p>}
          </section>}
        </div>
      </details>
      {approved && openScopeRun && <details className="card" open={scopeOpen} onToggle={(event) => setScopeOpen(event.currentTarget.open)}>
        <summary className="cursor-pointer font-semibold">Add a requirement and re-estimate</summary>
        <div className="mt-3 space-y-3">
          <p className="help">Enter the requirement you agreed on. This first version adds one functional requirement; it does not replace or remove existing requirements. The approved proposal and contract stay unchanged.</p>
          <label className="block">New functional requirement<textarea className="mt-1 w-full" value={addition}
            rows={3} maxLength={1200} disabled={busy} onChange={(event) => { setAddition(event.target.value); setScopePreview(null); }} /></label>
          <button type="button" disabled={busy || !addition.trim()} onClick={() => void action(async () => {
            setScopePreview(await api<ScopePreview>(`/runs/${id}/scope-revision-preview`, json({ requirement: addition })));
          })}>Preview scope change</button>
          {scopePreview && <section aria-label="Scope change preview" className="space-y-2">
            <p>Changes against approved proposal v{scopePreview.base_version}:</p>
            <p><strong>{scopePreview.requirement.id}:</strong> {scopePreview.requirement.text}</p>
            <p className="help">Confirming starts new estimation and may incur model usage. If the checks pass you get a separate, unapproved offer. Nothing is sent.</p>
            <button type="button" disabled={busy} onClick={() => void action(async () => {
              const result = await api<{ run_id: string }>(`/runs/${id}/scope-revision`, json({
                requirement: scopePreview.requirement.text, preview_id: scopePreview.preview_id,
              }));
              openScopeRun(result.run_id);
            })}>Confirm scope change and re-estimate</button>
          </section>}
        </div>
      </details>}
      {approved && <div className="card space-y-3">
        <h2>Implementation checklist</h2>
        <p className="help">Start from this approved version. Each task points to its original scope item.</p>
        <button type="button" className="secondary" disabled={busy} onClick={() => void action(async () => {
          setChecklist(await api<Checklist>(`/runs/${id}/implementation-checklist`));
        })}>Build checklist from approved proposal</button>
        {checklist && <>
          <ol className="list-decimal space-y-2 pl-5">{checklist.tasks.map((task) => <li key={task.source}>
            <p>{task.title}</p><p className="help">{task.source}. {task.acceptance}</p>
          </li>)}</ol>
          <button type="button" className="secondary" onClick={checklistFile}>Download checklist</button>
        </>}
      </div>}
      {error && <ErrorNote>{error}</ErrorNote>}
    </section>
  );
}

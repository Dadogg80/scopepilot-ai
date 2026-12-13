import type { Step } from "@/lib/api";

export const AGENTS = [
  ["meeting-intelligence-agent", "Meeting", "Picks requirements, decisions and exclusions out of the conversation."],
  ["scope-requirements-agent", "Scope", "Turns them into testable requirements and what is left out."],
  ["solution-architect-agent", "Architecture", "Decides what to reuse and what to build."],
  ["estimation-agent", "Estimate", "Splits the work into tasks with hours."],
  ["resource-planning-agent", "Plan", "Places the tasks with people and dates."],
  ["financial-agent", "Price", "Runs the calculator and assesses the margin."],
  ["risk-quality-agent", "Quality check", "Looks for gaps and risks before anything is written."],
  ["proposal-agent", "Proposal", "Writes the customer draft."],
] as const;

const STYLE = {
  done: ["✓", "border-accent bg-accent text-white"],
  running: ["•", "border-accent bg-white text-accent animate-pulse motion-reduce:animate-none"],
  failed: ["!", "border-bad bg-bad text-white"],
  waiting: ["", "border-line bg-white text-muted"],
};

export function seconds(step: Step, now: number): number | null {
  if (!step.started_at) return null;
  return Math.max(0, Math.round(((step.ended_at ? Date.parse(step.ended_at) : now) - Date.parse(step.started_at)) / 1000));
}

/** The eight agents as a timeline, each with what it did. */
export function Steps({ steps, now = 0, detail }: { steps: Step[]; now?: number; detail?: (name: string) => React.ReactNode }) {
  const byName = new Map(steps.map((step) => [step.name, step]));
  const transcription = byName.has("transcription") ? [["transcription", "Transcription", "Turns the audio into text."] as const] : [];
  const all = [...transcription, ...AGENTS];
  return (
    <ol>
      {all.map(([name, label, what], index) => {
        const step = byName.get(name);
        const state = step?.status ?? "waiting";
        const took = step ? seconds(step, now) : null;
        const tokens = (step?.input_tokens ?? 0) + (step?.output_tokens ?? 0);
        const body = detail?.(name);
        return (
          <li key={name} data-status={state} className="relative grid grid-cols-[2rem_1fr] gap-3 pb-4">
            {index < all.length - 1 && <span aria-hidden className={`absolute top-8 bottom-0 left-[0.95rem] w-0.5 ${state === "done" ? "bg-accent" : "bg-line"}`} />}
            <span aria-hidden className={`z-10 flex size-8 items-center justify-center rounded-full border-2 text-sm font-bold ${STYLE[state][1]}`}>{STYLE[state][0] || index + 1}</span>
            <div className={`card !p-4 ${state === "waiting" ? "opacity-70" : ""}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3>{label} <span className="sr-only">{state}</span></h3>
                <span className="help tabular-nums">{took !== null && `${took} s`}{tokens > 0 && `, ${tokens.toLocaleString("en")} tokens`}</span>
              </div>
              <p className="help">{what}</p>
              {body && (
                <details className="mt-2">
                  <summary className="text-sm font-semibold text-accent">Show result</summary>
                  <div className="mt-3">{body}</div>
                </details>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

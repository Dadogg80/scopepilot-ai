export type Source = "Scope" | "Proposal" | "Risk & Quality" | "Resource Planning";
export type Reason = { source: Source; text: string; count: number };

const PREFIXED: Exclude<Source, "Scope">[] = ["Proposal", "Risk & Quality", "Resource Planning"];

/** What a blocked run can do about each kind of blocker. */
export const HINTS: Record<Source, string> = {
  Scope: "The scope is missing something or contradicts itself. Add the missing information to the transcript and run again.",
  Proposal: "The draft was stopped because it contains wording or figures that must not reach the customer. Rephrasing the matching words in the transcript may help.",
  "Risk & Quality": "The quality check found a gap that blocks the proposal. Add the missing information to the transcript or answer the open questions, then run again.",
  "Resource Planning": "The resource plan could not be validated. Review the capacity conflict and revise the plan before continuing.",
};

/** One entry per distinct reason, with how many times it came. The backend gives one line per occurrence. */
export function groupReasons(reasons: string[]): Reason[] {
  const groups = new Map<string, Reason>();
  for (const reason of reasons) {
    const prefix = PREFIXED.find((name) => reason.startsWith(`${name}: `));
    const source: Source = prefix ?? "Scope";
    const text = prefix ? reason.slice(prefix.length + 2) : reason;
    const key = `${source}|${text}`;
    const known = groups.get(key);
    if (known) known.count += 1;
    else groups.set(key, { source, text, count: 1 });
  }
  return [...groups.values()];
}

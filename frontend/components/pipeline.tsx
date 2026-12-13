import { AGENTS } from "@/components/steps";
import type { Step } from "@/lib/api";

/** The eight agents at a glance; the link to the running one moves. */
export function Pipeline({ steps }: { steps: Step[] }) {
  const state = new Map(steps.map((s) => [s.name, s.status]));
  return (
    <ol aria-label="Pipeline" className="flex items-start overflow-x-auto pb-1">
      {AGENTS.map(([name, label], i) => {
        const status = state.get(name) ?? "waiting";
        const dot = { done: "bg-glow text-navy", running: "bg-white text-navy ring-4 ring-glow/50 animate-pulse motion-reduce:animate-none", failed: "bg-record text-white", waiting: "bg-white/15 text-white" }[status];
        return (
          <li key={name} className="flex min-w-20 flex-1 flex-col items-center gap-1 text-center">
            <div className="flex w-full items-center">
              <span className={`h-0.5 flex-1 ${i === 0 ? "invisible" : status === "running" ? "flowing" : status === "done" ? "bg-glow" : "bg-white/20"}`} />
              <span className={`flex size-9 items-center justify-center rounded-full text-sm font-bold ${dot}`}>{status === "done" ? "✓" : status === "failed" ? "!" : i + 1}</span>
              <span className={`h-0.5 flex-1 ${i === AGENTS.length - 1 ? "invisible" : status === "done" ? "bg-glow" : "bg-white/20"}`} />
            </div>
            <span className="text-xs">{label}<span className="sr-only"> {status}</span></span>
          </li>
        );
      })}
    </ol>
  );
}

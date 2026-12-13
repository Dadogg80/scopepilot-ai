/** Where the user is in a short flow. Finished steps can be revisited. */
export function Stepper({ steps, current, onGo }: { steps: readonly string[]; current: number; onGo: (index: number) => void }) {
  return (
    <ol aria-label="Steps" className="flex flex-wrap gap-2">
      {steps.map((label, index) => {
        const state = index < current ? "done" : index === current ? "current" : "next";
        const body = (
          <>
            <span aria-hidden className={`flex size-6 items-center justify-center rounded-full text-xs font-bold ${state === "next" ? "bg-line text-muted" : "bg-accent text-white dark:text-[#062b27]"}`}>
              {state === "done" ? "✓" : index + 1}
            </span>
            {label}
          </>
        );
        return (
          <li key={label} aria-current={state === "current" ? "step" : undefined}>
            {state === "done" ? (
              <button type="button" className="secondary flex items-center gap-2 !px-3 !py-1.5" onClick={() => onGo(index)}>
                {body}<span className="sr-only"> (done, go back)</span>
              </button>
            ) : (
              <span className={`flex items-center gap-2 rounded-md border px-3 py-1.5 font-medium ${state === "current" ? "border-accent bg-tint text-ink" : "border-line text-muted"}`}>{body}</span>
            )}
          </li>
        );
      })}
    </ol>
  );
}

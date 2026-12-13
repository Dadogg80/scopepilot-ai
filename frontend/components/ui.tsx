import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

const STATUS: Record<string, [string, string]> = {
  queued: ["Queued", "bg-paper text-muted"],
  running: ["Running", "bg-teal-50 text-accent"],
  awaiting_approval: ["Waiting for you", "bg-warn-bg text-warn"],
  approved: ["Approved", "bg-ok-bg text-ok"],
  ready: ["Finished", "bg-ok-bg text-ok"],
  needs_revision: ["Needs revision", "bg-warn-bg text-warn"],
  superseded: ["Superseded", "bg-paper text-muted"],
  blocked: ["Blocked", "bg-bad-bg text-bad"],
  failed: ["Failed", "bg-bad-bg text-bad"],
  green: ["Green margin", "bg-ok-bg text-ok"],
  yellow: ["Yellow margin", "bg-warn-bg text-warn"],
  red: ["Red margin", "bg-bad-bg text-bad"],
  blocking: ["Blocking", "bg-bad-bg text-bad"],
  important: ["Important", "bg-warn-bg text-warn"],
  optional: ["Optional", "bg-paper text-muted"],
  open: ["Open", "bg-warn-bg text-warn"],
  answered: ["Answered", "bg-teal-50 text-accent"],
  resolved: ["Resolved", "bg-ok-bg text-ok"],
  deferred: ["Deferred", "bg-paper text-muted"],
  reopened: ["Reopened", "bg-bad-bg text-bad"],
  high: ["High", "bg-bad-bg text-bad"],
  medium: ["Medium", "bg-warn-bg text-warn"],
  low: ["Low", "bg-paper text-muted"],
};

export function Chip({ status }: { status: string }) {
  const [label, colours] = STATUS[status] ?? [status, "bg-paper text-muted"];
  return <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${colours}`}>{label}</span>;
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="rounded-md bg-bad-bg px-4 py-3 text-bad">{children}</p>;
}

export function Document({ text, compact = false }: { text: string; compact?: boolean }) {
  return (
    <article className={`sheet document ${compact ? "compact" : ""}`}>
      <Markdown remarkPlugins={[remarkGfm]}>{text}</Markdown>
    </article>
  );
}

/** Where the margin sits against the 25 % and 35 % limits. Internal views only. */
export function MarginGauge({ percent, status }: { percent: string; status: string }) {
  const value = Math.max(0, Math.min(100, Number(percent)));
  return (
    <div>
      <p className="flex items-center gap-2"><span className="text-3xl font-semibold tabular-nums">{percent} %</span><Chip status={status} /></p>
      <div role="img" aria-label={`Margin ${percent} %, ${status}`} className="relative mt-2 h-2 rounded-full"
        style={{ background: "linear-gradient(90deg,#e9b7bc 0 25%,#f3d79a 25% 35%,#a9d9bf 35% 100%)" }}>
        <span className="absolute -top-1 h-4 w-1 rounded bg-navy" style={{ left: `calc(${value}% - 2px)` }} />
      </div>
      <p className="help mt-1">Red below 25 %, yellow below 35 %.</p>
    </div>
  );
}

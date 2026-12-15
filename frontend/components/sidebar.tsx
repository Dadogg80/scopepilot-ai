"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useSettings } from "@/components/settings-context";
import { ThemeToggle } from "@/components/theme";
import { Chip } from "@/components/ui";
import { api, type RunSummary } from "@/lib/api";
import { shortDate } from "@/lib/format";
import { currentProposals, projectDisplayKey, projectRuns, proposalStatus } from "@/lib/dashboard";
import type { HealthTone } from "@/lib/health";

const TONE: Record<HealthTone, string> = {
  ok: "text-glow",
  warn: "text-amber-200",
  bad: "text-red-200",
  neutral: "text-slate-200",
};

/** Always visible, also on mobile before the menu opens. Links to the Settings health section. Text and symbol carry the status, not colour alone. */
function HealthButton() {
  const { health, loading } = useSettings();
  return (
    <>
      <Link
        href="/settings#status"
        aria-describedby="health-detail"
        aria-busy={loading}
        title="Open health status in Settings"
        className={`flex min-h-11 min-w-11 items-center gap-2 rounded-lg !bg-white/10 px-3 py-2 text-sm font-medium focus-visible:outline-glow ${TONE[health.tone]}`}
      >
        <span aria-hidden className="font-bold">{health.symbol}</span>
        <span>Health: {health.label}</span>
      </Link>
      <span id="health-detail" className="sr-only">{health.detail}</span>
    </>
  );
}

function isRunPath(path: string, id: string): boolean {
  const href = `/runs/${id}`;
  return path === href || path.startsWith(href + "/");
}

function ProjectGroup({ group, path }: { group: RunSummary[]; path: string }) {
  const [latest, ...history] = group;
  const current = isRunPath(path, latest.id);
  const historicalCurrent = history.some((run) => isRunPath(path, run.id));
  return (
    <div className="rounded-lg border border-white/10">
      <Link href={`/runs/${latest.id}`} aria-current={current ? "page" : undefined}
        className={`block rounded-lg px-3 py-2 hover:bg-white/10 focus-visible:outline-glow ${current ? "bg-white/15" : ""}`}>
        <span className="block truncate text-sm font-semibold">{latest.project_name || "Unnamed project"}</span>
        <span className="block truncate text-xs text-slate-300">{latest.customer_name || latest.id.slice(0, 8)}</span>
        <span className="mt-1 flex flex-wrap items-center gap-2"><Chip status={latest.status} /><span className="text-xs text-slate-300">{shortDate(latest.created_at)}</span></span>
      </Link>
      {!!history.length && (
        <details open={historicalCurrent} className="border-t border-white/10 px-2 py-1.5">
          <summary className="cursor-pointer rounded px-1 py-1 text-xs text-slate-200 focus-visible:outline-glow">Previous runs ({history.length})</summary>
          <ul className="mt-1 space-y-1 border-l border-white/15 pl-2">
            {history.map((run) => {
              const selected = isRunPath(path, run.id);
              return <li key={run.id}>
                <Link href={`/runs/${run.id}`} aria-current={selected ? "page" : undefined}
                  className={`block rounded p-1.5 text-xs hover:bg-white/10 focus-visible:outline-glow ${selected ? "bg-white/15" : ""}`}>
                  <span className="flex flex-wrap items-center gap-1.5"><Chip status={run.status} /><span>{shortDate(run.created_at)}</span></span>
                  {run.proposal_version && <span className="block text-slate-300">Version {run.proposal_version}</span>}
                </Link>
              </li>;
            })}
          </ul>
        </details>
      )}
    </div>
  );
}

export function Sidebar() {
  const path = usePathname();
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [open, setOpen] = useState(false);

  // Reload on navigation and when the dashboard moves a run between folders.
  useEffect(() => {
    setOpen(false);
    let active = true;
    let sequence = 0;
    function reload() {
      const request = ++sequence;
      api<RunSummary[]>("/runs").then((list) => {
        if (active && request === sequence) setRuns(Array.isArray(list) ? list : []);
      }, () => {});
    }
    reload();
    window.addEventListener("scopepilot:run-visibility-changed", reload);
    window.addEventListener("focus", reload);
    return () => {
      active = false;
      window.removeEventListener("scopepilot:run-visibility-changed", reload);
      window.removeEventListener("focus", reload);
    };
  }, [path]);

  const activeRuns = runs.filter((run) => (run.visibility ?? "active") === "active");
  const groups = projectRuns(activeRuns);
  const waiting = currentProposals(activeRuns).filter((run) => proposalStatus(run) === "awaiting_approval").length;

  return (
    <aside className="bg-gradient-to-b from-[#10183a] via-[#14224d] to-[#0b3d45] p-4 text-white md:sticky md:top-0 md:flex md:h-screen md:flex-col md:gap-5 md:overflow-y-auto">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link href="/" className="flex items-center gap-2 text-lg font-semibold">
          <span aria-hidden className="flex size-8 items-center justify-center rounded-lg bg-glow font-bold text-navy">S</span>ScopePilot AI
        </Link>
        <div className="flex items-center gap-2">
          <HealthButton />
          <button type="button" className="!bg-white/10 !px-3 min-h-11 min-w-11 text-sm md:hidden focus-visible:outline-glow" aria-expanded={open} aria-controls="sidebar-menu" onClick={() => setOpen(!open)}>
            {open ? "Close" : "Menu"}{waiting > 0 && !open && <span className="ml-2 rounded-full bg-glow px-1.5 text-xs font-bold text-navy">{waiting}</span>}
          </button>
        </div>
      </div>
      <div id="sidebar-menu" className={`${open ? "mt-4 flex" : "hidden"} flex-col gap-5 md:mt-0 md:flex md:flex-1`}>
        <Link href="/new" className="rounded-lg bg-white px-3 py-2 text-center font-semibold text-navy">Prepare meeting</Link>
        <nav aria-label="Runs" className="space-y-1">
          <Link href="/workspace" className={`flex items-center justify-between rounded px-2 py-1.5 hover:bg-white/10 ${path === "/workspace" ? "bg-white/15" : ""}`} aria-current={path === "/workspace" ? "page" : undefined}>
            Dashboard{waiting > 0 && <span className="rounded-full bg-glow px-2 text-xs font-bold text-navy" title="Waiting for your decision"><span className="sr-only">Waiting for you: </span>{waiting}</span>}
          </Link>
          <p className="px-2 pt-3 text-xs font-semibold uppercase tracking-wide text-slate-300">Projects</p>
          {groups.map((group) => <ProjectGroup key={projectDisplayKey(group[0])} group={group} path={path} />)}
          {!groups.length && <p className="px-2 text-xs text-slate-300">No active projects.</p>}
          <div className="space-y-1 border-t border-white/10 pt-3">
            <a href="/workspace#archive" className="block rounded px-2 py-1.5 text-sm hover:bg-white/10 focus-visible:outline-glow">Archived runs</a>
            <a href="/workspace#trash" className="block rounded px-2 py-1.5 text-sm hover:bg-white/10 focus-visible:outline-glow">Trash</a>
          </div>
        </nav>
        <div className="mt-auto grid gap-3">
          <Link href="/settings" aria-current={path.startsWith("/settings") ? "page" : undefined} className={`flex min-h-11 items-center gap-2 rounded px-3 text-sm hover:bg-white/10 focus-visible:outline-glow ${path.startsWith("/settings") ? "bg-white/15" : ""}`}>
            <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" className="size-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <line x1="4" y1="21" x2="4" y2="14" /><line x1="4" y1="10" x2="4" y2="3" />
              <line x1="12" y1="21" x2="12" y2="12" /><line x1="12" y1="8" x2="12" y2="3" />
              <line x1="20" y1="21" x2="20" y2="16" /><line x1="20" y1="12" x2="20" y2="3" />
              <line x1="1" y1="14" x2="7" y2="14" /><line x1="9" y1="8" x2="15" y2="8" /><line x1="17" y1="16" x2="23" y2="16" />
            </svg>
            Settings
          </Link>
          <ThemeToggle /><p className="text-xs text-slate-300">Local, single user. Nothing is sent to customers.</p>
        </div>
      </div>
    </aside>
  );
}

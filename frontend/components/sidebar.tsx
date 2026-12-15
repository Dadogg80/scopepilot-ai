"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useSettings } from "@/components/settings-context";
import { ThemeToggle } from "@/components/theme";
import { api, type RunSummary } from "@/lib/api";
import { projectNavigationGroups, versionStatusLabel } from "@/lib/project-navigation";

const WorkspaceRuns = createContext<RunSummary[]>([]);
export function useWorkspaceRuns() { return useContext(WorkspaceRuns); }

function atRun(path: string, id: string) {
  return path === `/runs/${id}` || path.startsWith(`/runs/${id}/`);
}

export function Sidebar({ children }: { children?: ReactNode }) {
  const path = usePathname();
  const { health } = useSettings();
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    setOpen(false);
    let active = true;
    let sequence = 0;
    function reload() {
      const request = ++sequence;
      api<RunSummary[]>("/runs").then((list) => {
        if (active && request === sequence) {
          setRuns(Array.isArray(list) ? list : []);
          setLoaded(true);
          setLoadFailed(false);
        }
      }, () => {
        if (active && request === sequence) setLoadFailed(true);
      });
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

  const groups = projectNavigationGroups(runs);
  const selected = groups.find((group) => group.some((run) => atRun(path, run.id)));
  const onSettings = path.startsWith("/settings");

  return (
    <div className="workspace-frame min-h-screen">
      <header className="workspace-top no-print">
        <div className="flex min-w-0 items-center gap-3">
          <button type="button" ref={toggle} aria-expanded={open} aria-controls="workspace-projects"
            className="workspace-menu min-h-11 !px-3 text-sm md:hidden"
            onClick={() => setOpen((value) => !value)}>
            {open ? "Close menu" : "Menu"}
          </button>
          <Link href="/workspace" className="truncate font-semibold tracking-tight">ScopePilot AI</Link>
          <span aria-hidden="true" className="hidden text-muted sm:inline">/</span>
          <span className="hidden truncate text-sm text-muted sm:inline">{onSettings ? "Settings" : selected?.[0].project_name || "Workspace"}</span>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <Link href="/settings#status" title={health.detail} className="hidden min-h-11 items-center px-2 text-sm text-muted hover:underline sm:flex">Health: {health.label}</Link>
          <Link href="/new" aria-label="Prepare meeting" className="workspace-new flex min-h-11 items-center rounded-md px-3 text-sm font-semibold">
            <span className="sm:hidden">New</span><span className="hidden sm:inline">Prepare meeting</span>
          </Link>
        </div>
      </header>
      <aside id="workspace-projects" className={`workspace-rail ${open ? "block" : "hidden"} md:block`}
        onKeyDown={(event) => {
          if (event.key === "Escape" && open) { setOpen(false); toggle.current?.focus(); }
        }}>
        <nav aria-label="Workspace navigation" className="grid gap-1">
          <Link href="/workspace" className="workspace-link" aria-current={path === "/workspace" ? "page" : undefined}>Dashboard</Link>
          <Link href="/settings" className="workspace-link" aria-current={onSettings ? "page" : undefined}>Settings</Link>
        </nav>
        <nav aria-label="Projects" className="my-5 border-y border-line py-4">
          <h2 className="px-3 pb-2 text-xs font-semibold uppercase tracking-wider text-muted">Projects</h2>
          <ul className="grid gap-1">
            {groups.map(([latest, ...history]) => {
              const current = atRun(path, latest.id);
              const inside = current || history.some((run) => atRun(path, run.id));
              return <li key={latest.lineage_id || latest.id}>
                <Link href={`/runs/${latest.id}`} onClick={() => setOpen(false)} aria-current={current ? "page" : undefined}
                  data-project-current={inside || undefined} className="workspace-link min-w-0">
                  <span className="block truncate font-medium">{latest.project_name || "Unnamed project"}</span>
                  <span className="block truncate text-xs text-muted">{latest.customer_name ? `${latest.customer_name} · ` : ""}{versionStatusLabel(latest.approval_status ?? latest.status)}</span>
                </Link>
              </li>;
            })}
          </ul>
          {loadFailed && <p className="px-3 py-2 text-sm text-muted">Could not refresh projects.</p>}
          {!groups.length && !loadFailed && <p className="px-3 py-2 text-sm text-muted">{loaded ? "No active projects." : "Loading projects…"}</p>}
        </nav>
        <nav aria-label="History folders" className="grid gap-1">
          <a href="/workspace#archive" onClick={() => setOpen(false)} className="workspace-link">Archived runs</a>
          <a href="/workspace#trash" onClick={() => setOpen(false)} className="workspace-link">Trash</a>
        </nav>
        <div className="mt-4 border-t border-line pt-4"><ThemeToggle /></div>
      </aside>
      <WorkspaceRuns.Provider value={runs}>{children}</WorkspaceRuns.Provider>
    </div>
  );
}

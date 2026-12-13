"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ThemeToggle } from "@/components/theme";
import { Chip } from "@/components/ui";
import { api, type RunSummary } from "@/lib/api";

export function Sidebar() {
  const path = usePathname();
  const [runs, setRuns] = useState<RunSummary[]>([]);

  // Reload on navigation, so a new run or decision shows up.
  useEffect(() => {
    api<RunSummary[]>("/runs").then((list) => setRuns(Array.isArray(list) ? list : []), () => setRuns([]));
  }, [path]);

  return (
    <aside className="flex flex-col gap-5 bg-gradient-to-b from-[#10183a] via-[#14224d] to-[#0b3d45] p-4 text-white md:sticky md:top-0 md:h-screen md:overflow-y-auto">
      <Link href="/" className="flex items-center gap-2 text-lg font-semibold">
        <span aria-hidden className="flex size-8 items-center justify-center rounded-lg bg-glow font-bold text-navy">S</span>ScopePilot AI
      </Link>
      <Link href="/new" className="rounded-lg bg-white px-3 py-2 text-center font-semibold text-navy">Prepare meeting</Link>
      <nav aria-label="Recent runs" className="space-y-1">
        <Link href="/" className="block rounded px-2 py-1 hover:bg-white/10" aria-current={path === "/" ? "page" : undefined}>All runs</Link>
        {runs.slice(0, 12).map((run) => (
          <Link key={run.id} href={`/runs/${run.id}`} className={`block rounded px-2 py-1.5 hover:bg-white/10 ${path.startsWith(`/runs/${run.id}`) ? "bg-white/15" : ""}`}>
            <span className="block truncate text-sm">{run.customer_name || run.id.slice(0, 8)}</span>
            <Chip status={run.status} />
          </Link>
        ))}
      </nav>
      <div className="mt-auto grid gap-3"><ThemeToggle /><p className="text-xs text-slate-300">Local, single user. Nothing is sent to customers.</p></div>
    </aside>
  );
}

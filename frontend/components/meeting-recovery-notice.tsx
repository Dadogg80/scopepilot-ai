"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { listDrafts } from "@/lib/meeting-drafts";

export function MeetingRecoveryNotice() {
  const path = usePathname();
  const [count, setCount] = useState(0);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let active = true;
    listDrafts().then((drafts) => {
      if (active) { setCount(drafts.length); setUnavailable(false); }
    }, () => {
      if (active) setUnavailable(true);
    });
    return () => { active = false; };
  }, [path]);

  if (path === "/new") return null;
  if (unavailable) return <p role="status" className="card mb-6">Local meeting recovery is unavailable. Check browser storage before starting a meeting.</p>;
  if (!count) return null;
  return (
    <aside className="card mb-6" aria-label="Saved meeting drafts">
      <p>You have {count === 1 ? "an unfinished meeting" : `${count} unfinished meetings`} saved on this device.</p>
      <Link href="/new" className="underline">Review or recover saved meetings</Link>
    </aside>
  );
}

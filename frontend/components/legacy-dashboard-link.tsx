"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export function LegacyDashboardLink() {
  const router = useRouter();

  useEffect(() => {
    function redirect() {
      if (["#all-runs", "#archive", "#trash"].includes(window.location.hash)) {
        router.replace(`/workspace${window.location.hash}`);
      }
    }
    redirect();
    window.addEventListener("hashchange", redirect);
    return () => window.removeEventListener("hashchange", redirect);
  }, [router]);

  return null;
}

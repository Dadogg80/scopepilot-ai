"use client";

import { useEffect, useState } from "react";

export function ThemeToggle() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    let saved: string | null = null;
    try { saved = localStorage.getItem("theme"); } catch {}
    setDark(saved ? saved === "dark" : !!window.matchMedia?.("(prefers-color-scheme: dark)").matches);
  }, []);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  function toggle() {
    try { localStorage.setItem("theme", dark ? "light" : "dark"); } catch {}
    setDark(!dark);
  }

  return (
    <button type="button" aria-pressed={dark} onClick={toggle} className="!bg-white/10 text-sm">
      {dark ? "Light mode" : "Dark mode"}
    </button>
  );
}

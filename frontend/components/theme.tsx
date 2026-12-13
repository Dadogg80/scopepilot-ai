"use client";

import { useSettings } from "@/components/settings-context";
import { THEME_SCRIPT } from "@/lib/settings";

/**
 * Pre-paint theme script in <head>. The server HTML keeps an executable type, so it runs during parsing.
 * On the client the type becomes text/plain (a data block). React then does not warn about a script tag
 * rendered by a component, and the script is not run again. Pattern: Next.js "Preventing flash" guide.
 */
export function ThemeScript() {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }}
    />
  );
}

/** Flips between light and dark. Choosing "dark" or "light" here is a deliberate preference, not "system". */
export function ThemeToggle() {
  const { resolvedDark, updatePreferences } = useSettings();
  return (
    <button
      type="button"
      aria-pressed={resolvedDark}
      onClick={() => updatePreferences({ theme: resolvedDark ? "light" : "dark" })}
      className="!bg-white/10 min-h-11 text-sm focus-visible:outline-glow"
    >
      {resolvedDark ? "Light mode" : "Dark mode"}
    </button>
  );
}

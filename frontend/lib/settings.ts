// Local preferences only. Nothing here is customer data, and nothing is sent to the server.
// Stored as one JSON object. The legacy "theme" key (light | dark) is read once and then removed.

export const THEMES = ["light", "dark", "system"] as const;
export type Theme = (typeof THEMES)[number];

export const LANGUAGES = ["en", "no"] as const;
export type Language = (typeof LANGUAGES)[number];

export const MARKETS = ["ES-IT", "NO-UK"] as const;
export type Market = (typeof MARKETS)[number];

export type Preferences = {
  theme: Theme;
  language: Language;
  market: Market;
  autoRefresh: boolean;
  /** Seconds between automatic health checks (GET only). */
  refreshInterval: number;
};

export const DEFAULT_PREFERENCES: Preferences = {
  theme: "system",
  language: "en",
  market: "ES-IT",
  autoRefresh: true,
  refreshInterval: 60,
};

export const REFRESH_INTERVAL_MIN = 15;
export const REFRESH_INTERVAL_MAX = 3600;
export const PREFERENCES_KEY = "scopepilot.preferences";
export const LEGACY_THEME_KEY = "theme";

const isOneOf = <T extends readonly string[]>(list: T, value: unknown): value is T[number] =>
  typeof value === "string" && (list as readonly string[]).includes(value);

/** Validates each field on its own. Invalid values fall back to `base`, never to a guess. */
export function parsePreferences(raw: unknown, base: Preferences = DEFAULT_PREFERENCES, legacyTheme?: unknown): Preferences {
  const body: Record<string, unknown> = typeof raw === "object" && raw !== null && !Array.isArray(raw)
    ? (raw as Record<string, unknown>)
    : {};
  const interval = body.refreshInterval;
  return {
    theme: isOneOf(THEMES, body.theme) ? body.theme : isOneOf(THEMES, legacyTheme) ? legacyTheme : base.theme,
    language: isOneOf(LANGUAGES, body.language) ? body.language : base.language,
    market: isOneOf(MARKETS, body.market) ? body.market : base.market,
    autoRefresh: typeof body.autoRefresh === "boolean" ? body.autoRefresh : base.autoRefresh,
    refreshInterval:
      typeof interval === "number" && Number.isInteger(interval) && interval >= REFRESH_INTERVAL_MIN && interval <= REFRESH_INTERVAL_MAX
        ? interval
        : base.refreshInterval,
  };
}

/** The browser's localStorage, or undefined when storage is blocked (some privacy modes throw on access). */
export function getBrowserStorage(): Storage | undefined {
  try {
    return typeof window === "undefined" ? undefined : window.localStorage;
  } catch {
    return undefined;
  }
}

export function readStoredPreferences(storage: Storage | undefined): Preferences {
  if (!storage) return DEFAULT_PREFERENCES;
  let parsed: unknown = null;
  let legacy: unknown = undefined;
  try {
    const stored = storage.getItem(PREFERENCES_KEY);
    if (stored !== null) {
      try {
        parsed = JSON.parse(stored);
      } catch {
        parsed = null; // corrupt JSON is ignored, defaults apply
      }
    }
    legacy = storage.getItem(LEGACY_THEME_KEY) ?? undefined;
  } catch {
    return DEFAULT_PREFERENCES;
  }
  return parsePreferences(parsed, DEFAULT_PREFERENCES, legacy);
}

/** Returns false when storage refuses the write. The preferences then stay in memory only. */
export function writeStoredPreferences(storage: Storage | undefined, preferences: Preferences): boolean {
  if (!storage) return false;
  try {
    storage.setItem(PREFERENCES_KEY, JSON.stringify(preferences));
  } catch {
    return false;
  }
  try {
    storage.removeItem(LEGACY_THEME_KEY);
  } catch {
    // The stale legacy key is harmless: the new key always wins.
  }
  return true;
}

export function resolveDark(theme: Theme, systemDark: boolean): boolean {
  return theme === "dark" || (theme === "system" && systemDark);
}

/**
 * Runs synchronously in <head> before the first paint, so a dark page does not flash light.
 * It must match readStoredPreferences: the new key first, then the legacy key, then the system.
 */
export const THEME_SCRIPT = `(function(){try{var t=null;try{var p=JSON.parse(localStorage.getItem(${JSON.stringify(PREFERENCES_KEY)})||"null");if(p&&(p.theme==="light"||p.theme==="dark"||p.theme==="system"))t=p.theme}catch(e){}if(t===null)t=localStorage.getItem(${JSON.stringify(LEGACY_THEME_KEY)});var d=t==="dark"||(t!=="light"&&!!window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.classList.toggle("dark",d)}catch(e){}})();`;

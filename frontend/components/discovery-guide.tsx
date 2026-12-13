"use client";

import { useState } from "react";
import { DISCOVERY, guideText, type Lang, LANGS, QUESTION_COUNT } from "@/lib/discovery";
import { download } from "@/lib/download";

type Props = {
  lang: Lang;
  onLang: (lang: Lang) => void;
  asked: string[];
  onToggle: (id: string) => void;
  /** Keeps radio groups apart when the guide is on the page twice. */
  name: string;
  /** true opens every theme, "first" only the first, false none. */
  open?: boolean | "first";
};

/** The interview guide as a checklist. Ticks stay in the browser and are not sent to the agents. */
export function DiscoveryGuide({ lang, onLang, asked, onToggle, name, open = true }: Props) {
  const [copied, setCopied] = useState<"" | "yes" | "no">("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(guideText(lang, asked));
      setCopied("yes");
    } catch {
      setCopied("no");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <fieldset className="flex items-center gap-4">
          <legend className="sr-only">Language of the questions</legend>
          {LANGS.map(([id, label]) => (
            <label key={id} className="flex items-center gap-1.5">
              <input type="radio" name={`${name}-lang`} className="accent-accent" checked={lang === id} onChange={() => onLang(id)} />
              {label}
            </label>
          ))}
        </fieldset>
        <span className="help tabular-nums">{asked.length} of {QUESTION_COUNT} asked</span>
      </div>

      {DISCOVERY.map((theme, index) => (
        <details key={theme.id} open={open === "first" ? index === 0 : open} className="rounded-xl border border-line bg-surface px-4 py-3">
          <summary className="font-semibold">
            {theme.title[lang]}
            <span className="help ml-2 font-normal tabular-nums">{theme.questions.filter((q) => asked.includes(q.id)).length}/{theme.questions.length}</span>
          </summary>
          <ul className="mt-3 space-y-2">
            {theme.questions.map((q) => (
              <li key={q.id}>
                <label className="flex items-start gap-2">
                  <input type="checkbox" className="mt-1 shrink-0" checked={asked.includes(q.id)} onChange={() => onToggle(q.id)} />
                  <span>
                    {q.text[lang]}
                    {q.sizing && <span className="ml-2 rounded-full bg-tint px-2 py-0.5 text-xs font-semibold text-accent">Sizes the estimate</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </details>
      ))}

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="secondary" onClick={copy}>Copy as Markdown</button>
        <button type="button" className="secondary" onClick={() => download(guideText(lang, asked), `interview-guide-${lang}.md`)}>Download</button>
        <span role="status" className="help">{copied === "yes" ? "Copied." : copied === "no" ? "Copy failed. Use Download." : ""}</span>
      </div>
      <p className="help">Questions marked “Sizes the estimate” decide hours and price. If they are not answered, the agents list them as open questions.</p>
    </div>
  );
}

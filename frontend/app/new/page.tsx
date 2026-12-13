"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DiscoveryGuide } from "@/components/discovery-guide";
import { useSettings } from "@/components/settings-context";
import { Recorder } from "@/components/recorder";
import { Stepper } from "@/components/stepper";
import { api } from "@/lib/api";
import type { Lang } from "@/lib/discovery";
import type { Market } from "@/lib/settings";
import { toWav } from "@/lib/wav";

const FLOW = ["Meeting", "Scope", "Architecture", "Estimate", "Plan", "Price", "Quality check", "Proposal"];
const STEPS = ["Prepare", "Meeting", "Check and start"] as const;
const TITLES = ["Prepare the meeting", "The meeting", "Check and start"] as const;
const MARKETS = { "ES-IT": "Spain and Italy", "NO-UK": "Norway and the UK" } as const;

const SOURCES = [
  { id: "record", title: "Record meeting", text: "Use this computer's microphone." },
  { id: "upload", title: "Upload audio", text: "A recording you already have." },
  { id: "paste", title: "Paste transcript", text: "Notes or a finished transcript." },
] as const;

type Source = (typeof SOURCES)[number]["id"];

export default function NewRun() {
  const router = useRouter();
  const { preferences } = useSettings();
  const [step, setStep] = useState(0);
  const [customer, setCustomer] = useState("");
  const [project, setProject] = useState("");
  // Defaults follow the saved settings until the user picks a value here. A manual choice is kept.
  const [market, setMarket] = useState<Market>(preferences.market);
  const [marketEdited, setMarketEdited] = useState(false);
  const [startDate, setStartDate] = useState("");
  const [lang, setLang] = useState<Lang>(preferences.language);
  const [langEdited, setLangEdited] = useState(false);

  useEffect(() => {
    if (!marketEdited) setMarket(preferences.market);
  }, [preferences.market, marketEdited]);
  useEffect(() => {
    if (!langEdited) setLang(preferences.language);
  }, [preferences.language, langEdited]);

  const chooseMarket = (value: Market) => {
    setMarket(value);
    setMarketEdited(true);
  };
  const chooseLang = (value: Lang) => {
    setLang(value);
    setLangEdited(true);
  };
  const [asked, setAsked] = useState<string[]>([]);
  const [source, setSource] = useState<Source>("record");
  const [transcript, setTranscript] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  const toggle = (id: string) => setAsked((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]));
  const words = transcript.trim() ? transcript.trim().split(/\s+/).length : 0;
  const guide = { lang, onLang: chooseLang, asked, onToggle: toggle };

  async function transcribe(audio: Blob, name: string) {
    setTranscribing(true);
    setError("");
    try {
      const form = new FormData();
      form.set("audio", await toWav(audio, name));
      const reply = await api<{ transcript: string }>("/transcriptions", { method: "POST", body: form });
      // Add to what is there, so a second recording does not wipe corrections.
      setTranscript((old) => (old.trim() ? `${old}\n${reply.transcript}` : reply.transcript));
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setTranscribing(false);
    }
  }

  async function start() {
    if (!transcript.trim()) {
      setError("Add the meeting first: record it, upload audio or paste a transcript.");
      return;
    }
    const form = new FormData();
    form.set("transcript", transcript);
    form.set("customer_name", customer);
    form.set("project_name", project);
    form.set("market", market);
    if (startDate) form.set("start_date", startDate);
    setStarting(true);
    setError("");
    try {
      const { run_id } = await api<{ run_id: string }>("/runs", { method: "POST", body: form });
      router.push(`/runs/${run_id}`);
    } catch (problem) {
      setError((problem as Error).message);
      setStarting(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="space-y-4">
        <h1 className="!text-3xl text-balance">{TITLES[step]}</h1>
        <Stepper steps={STEPS} current={step} onGo={setStep} />
      </header>

      {step === 0 && (
        <form className="space-y-8" onSubmit={(e) => { e.preventDefault(); setError(""); setStep(1); }}>
          <section className="hero space-y-2">
            <p className="max-w-prose text-lg text-slate-200">
              Get ready, then start the meeting. ScopePilot turns what was said into scope, hours, plan, price and a draft proposal. Nothing is final or sent until you approve it.
            </p>
            <details className="text-sm text-slate-200">
              <summary>What happens after the meeting</summary>
              <ol className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
                {FLOW.map((name, i) => <li key={name}>{i + 1}. {name}</li>)}
                <li>9. Your approval</li>
              </ol>
            </details>
          </section>

          <section aria-labelledby="who" className="space-y-4">
            <h2 id="who">Who is the meeting with?</h2>
            <div className="grid gap-5 sm:grid-cols-2">
              <label>Customer name
                <input required className="mt-1 w-full" value={customer} onChange={(e) => setCustomer(e.target.value)} placeholder="Fjordvik Reiseservice" />
                <span className="help">Printed on the proposal.</span>
              </label>
              <label>Project name
                <input required className="mt-1 w-full" value={project} onChange={(e) => setProject(e.target.value)} placeholder="Customer portal" />
                <span className="help">A short title the customer recognises.</span>
              </label>
              <label>Market
                <select className="mt-1 w-full" value={market} onChange={(e) => chooseMarket(e.target.value as Market)}>
                  {Object.entries(MARKETS).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                </select>
                <span className="help">Chooses the rate card used for the price.</span>
              </label>
              <label>Project start (optional)
                <input type="date" className="mt-1 w-full" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
                <span className="help">Where the plan starts. Empty means next Monday.</span>
              </label>
            </div>
          </section>

          <section aria-labelledby="guide" className="space-y-3">
            <div>
              <h2 id="guide">Questions to ask the customer</h2>
              <p className="help">Choose the language, read through the questions and bring them to the meeting. They also appear beside the recording.</p>
            </div>
            <DiscoveryGuide {...guide} name="prepare" open="first" />
          </section>

          <div className="sticky bottom-0 -mx-4 flex flex-wrap items-center gap-3 border-t border-line bg-paper/95 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6 md:-mx-10 md:px-10">
            <button className="!px-6 !py-3 text-base">Start the meeting</button>
            <span className="help">You add the recording or transcript in the next step.</span>
          </div>
        </form>
      )}

      {/* Stays mounted, so moving between steps does not cut off a recording. */}
      <div hidden={step !== 1} className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <section aria-label="Add the meeting" className="space-y-4">
          <div role="tablist" aria-label="How to add the meeting" className="grid gap-2 sm:grid-cols-3">
            {SOURCES.map((item) => (
              <button key={item.id} type="button" role="tab" aria-selected={source === item.id} aria-controls="source-panel" className="tab" onClick={() => setSource(item.id)}>
                <strong className="block">{item.title}</strong>
                <span className="text-sm">{item.text}</span>
              </button>
            ))}
          </div>
          <div role="tabpanel" id="source-panel" className="panel space-y-3">
            <div hidden={source !== "record"}>
              <Recorder disabled={transcribing} onRecorded={(audio) => transcribe(audio, "meeting.webm")} />
            </div>
            {source === "upload" && (
              <label className="block">
                Audio file
                <input type="file" accept="audio/*" className="mt-1 block w-full" disabled={transcribing}
                  onChange={(e) => e.target.files?.[0] && transcribe(e.target.files[0], e.target.files[0].name)} />
                <span className="help">WAV, MP3, M4A and similar. Transcription starts when you pick the file. Record only with consent.</span>
              </label>
            )}
            {source === "paste" && (
              <label className="block">
                Transcript
                <textarea rows={10} className="mt-1 w-full" value={transcript} onChange={(e) => setTranscript(e.target.value)}
                  placeholder={"[00:00] Speaker 1: We need a customer portal where customers can see their bookings.\n[00:09] Speaker 2: And a mobile app?\n[00:12] Speaker 1: Not now."} />
                <span className="help">Speaker names and timestamps help, but are not required.</span>
              </label>
            )}
            {transcribing && <p role="status" className="font-medium text-accent">Transcribing the audio. This can take a minute…</p>}
          </div>
          {error && step === 1 && <p role="alert" className="border-l-4 border-record bg-red-50 p-3 text-[#121a33]">{error}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="secondary" onClick={() => setStep(0)}>Back</button>
            <button type="button" disabled={!words || transcribing} onClick={() => { setError(""); setStep(2); }}>Continue to check</button>
            <span role="status" className="help">{words ? `Transcript ready: ${words} words.` : "Nothing added yet."}</span>
          </div>
        </section>
        <aside aria-label="Interview guide" className="space-y-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto">
          <h2>Interview guide</h2>
          <DiscoveryGuide {...guide} name="meeting" open={false} />
        </aside>
      </div>

      {step === 2 && (
        <div className="space-y-6">
          <section className="space-y-2">
            <h2>Check the transcript</h2>
            <p className="help">Correct names, numbers and anything misheard. The agents only know what is written here.</p>
            <textarea aria-label="Transcript" rows={14} className="w-full" value={transcript} onChange={(e) => setTranscript(e.target.value)} />
          </section>
          <section aria-label="Summary" className="card">
            <div className="flex items-start justify-between gap-3">
              <dl className="grid gap-x-8 gap-y-1 sm:grid-cols-2">
                <div><dt className="help">Customer</dt><dd className="font-medium">{customer}</dd></div>
                <div><dt className="help">Project</dt><dd className="font-medium">{project}</dd></div>
                <div><dt className="help">Market</dt><dd>{MARKETS[market]}</dd></div>
                <div><dt className="help">Project start</dt><dd>{startDate || "Next Monday"}</dd></div>
              </dl>
              <button type="button" className="secondary" onClick={() => setStep(0)}>Edit</button>
            </div>
          </section>
          {error && <p role="alert" className="border-l-4 border-record bg-red-50 p-3 text-[#121a33]">{error}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="secondary" onClick={() => setStep(1)}>Back</button>
            <button type="button" disabled={starting || transcribing} onClick={start}>{starting ? "Starting…" : "Start the run"}</button>
            <span className="help">A run takes about a minute. You can follow each step on the next page.</span>
          </div>
        </div>
      )}
    </div>
  );
}

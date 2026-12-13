"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Recorder } from "@/components/recorder";
import { api } from "@/lib/api";
import { toWav } from "@/lib/wav";

const FLOW = [
  ["Meeting", "What was said"],
  ["Scope", "What is in and out"],
  ["Architecture", "What to build or reuse"],
  ["Estimate", "Hours per task"],
  ["Plan", "Who and when"],
  ["Price", "Calculated, not guessed"],
  ["Quality check", "Risks and gaps"],
  ["Proposal", "The customer document"],
];

const SOURCES = [
  { id: "record", title: "Record meeting", text: "Use this computer's microphone." },
  { id: "upload", title: "Upload audio", text: "A recording you already have." },
  { id: "paste", title: "Paste transcript", text: "Notes or a finished transcript." },
] as const;

type Source = (typeof SOURCES)[number]["id"];

export default function NewRun() {
  const router = useRouter();
  const [source, setSource] = useState<Source>("record");
  const [transcript, setTranscript] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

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

  async function start(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!transcript.trim()) {
      setError("Add the meeting first: record it, upload audio or paste a transcript.");
      return;
    }
    const form = new FormData(event.currentTarget);
    form.set("transcript", transcript);
    if (!form.get("start_date")) form.delete("start_date");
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
    <div className="space-y-10">
      <section className="hero">
        <h1 className="!text-3xl text-balance">From a customer meeting to a proposal you can sign off</h1>
        <p className="mt-3 max-w-prose text-lg text-slate-200">
          ScopePilot reads what was said, works out the scope, hours, plan and price, and writes a draft proposal.
          Nothing is final or sent until you approve it.
        </p>
        <ol className="mt-6 grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
          {FLOW.map(([name, text], i) => (
            <li key={name} className="rounded-lg bg-white/10 px-3 py-2">
              <strong>{i + 1}. {name}</strong>
              <span className="block text-sm text-slate-200">{text}</span>
            </li>
          ))}
          <li className="border-t-2 border-navy bg-navy px-3 py-2 text-white">
            <strong>Your approval</strong>
            <span className="block text-sm">You decide</span>
          </li>
        </ol>
      </section>

      <section className="space-y-4">
        <h2>1. Add the meeting</h2>
        <div role="tablist" aria-label="How to add the meeting" className="grid gap-2 sm:grid-cols-3">
          {SOURCES.map((item) => (
            <button key={item.id} type="button" role="tab" aria-selected={source === item.id} className="tab" onClick={() => setSource(item.id)}>
              <strong className="block">{item.title}</strong>
              <span className="text-sm">{item.text}</span>
            </button>
          ))}
        </div>
        <div role="tabpanel" className="panel">
          {/* Stays mounted, so switching tabs does not cut off a recording. */}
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
          {source === "paste" && <p className="help">Paste into the box below. Speaker names and timestamps help, but are not required.</p>}
          {transcribing && <p role="status" className="mt-3 font-medium text-accent">Transcribing the audio. This can take a minute…</p>}
        </div>
      </section>

      <section className="space-y-2">
        <h2>2. Check the transcript</h2>
        <p className="help">Correct names, numbers and anything misheard. The agents only know what is written here.</p>
        <textarea aria-label="Transcript" rows={12} className="w-full" value={transcript} onChange={(e) => setTranscript(e.target.value)}
          placeholder={"[00:00] Speaker 1: We need a customer portal where customers can see their bookings.\n[00:09] Speaker 2: And a mobile app?\n[00:12] Speaker 1: Not now."} />
      </section>

      <form onSubmit={start} className="space-y-4">
        <h2>3. Name it and start</h2>
        <div className="grid gap-5 sm:grid-cols-2">
          <label>Customer name
            <input name="customer_name" required className="mt-1 w-full" placeholder="Fjordvik Reiseservice" />
            <span className="help">Printed on the proposal.</span>
          </label>
          <label>Project name
            <input name="project_name" required className="mt-1 w-full" placeholder="Customer portal" />
            <span className="help">A short title the customer recognises.</span>
          </label>
          <label>Market
            <select name="market" className="mt-1 w-full" defaultValue="ES-IT">
              <option value="ES-IT">Spain and Italy</option>
              <option value="NO-UK">Norway and the UK</option>
            </select>
            <span className="help">Chooses the rate card used for the price.</span>
          </label>
          <label>Project start (optional)
            <input type="date" name="start_date" className="mt-1 w-full" />
            <span className="help">Where the plan starts. Empty means next Monday.</span>
          </label>
        </div>
        {error && <p role="alert" className="border-l-4 border-record bg-red-50 p-3">{error}</p>}
        <button disabled={starting || transcribing}>{starting ? "Starting…" : "Start the run"}</button>
        <p className="help">A run takes about a minute. You can follow each step on the next page.</p>
      </form>
    </div>
  );
}

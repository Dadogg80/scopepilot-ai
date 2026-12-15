"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { DiscoveryGuide } from "@/components/discovery-guide";
import { useSettings } from "@/components/settings-context";
import { clock, Recorder, type RecordingState } from "@/components/recorder";
import { Stepper } from "@/components/stepper";
import { api } from "@/lib/api";
import type { Lang } from "@/lib/discovery";
import type { Market } from "@/lib/settings";
import { audioSegments, transcribeSegments } from "@/lib/wav";
import { confirmsTranscript } from "@/lib/transcript-confirmation";
import {
  appendRecordingChunk, createRecording, deleteDraft, listDrafts, listRecordings, loadRecording, saveDraft,
  type MeetingDraft, type MeetingRecording,
} from "@/lib/meeting-drafts";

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
  const [transcriptionProgress, setTranscriptionProgress] = useState<{ index: number; total: number } | null>(null);
  const [savingAudio, setSavingAudio] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const [draftId, setDraftId] = useState("");
  const [recovery, setRecovery] = useState<MeetingDraft[] | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [storageAvailable, setStorageAvailable] = useState(true);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const [recordingState, setRecordingState] = useState<RecordingState>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [recordings, setRecordings] = useState<MeetingRecording[]>([]);
  const [transcribedRecordings, setTranscribedRecordings] = useState<string[]>([]);
  const [activePanel, setActivePanel] = useState<"transcript" | "guide">("transcript");
  const [unsavedAudio, setUnsavedAudio] = useState<Blob | null>(null);
  const [audioSaveFailed, setAudioSaveFailed] = useState(false);
  const [audioUrl, setAudioUrl] = useState("");
  const [submittedRun, setSubmittedRun] = useState("");
  const queue = useRef<Promise<void>>(Promise.resolve());
  const saveSequence = useRef(0);
  const transcribingRef = useRef(false);
  const savingAudioRef = useRef(false);
  const allowNavigation = useRef(false);
  const submitted = useRef(false);
  const snapshot = useRef<MeetingDraft | null>(null);

  snapshot.current = draftId ? {
    id: draftId, updatedAt: Date.now(), customer, project, market, startDate, lang, step, asked, source, transcript, transcribedRecordings,
  } : null;

  function persist(draft: MeetingDraft): Promise<void> {
    const sequence = ++saveSequence.current;
    setSaveState("saving");
    const operation = queue.current.catch(() => {}).then(() => saveDraft(draft));
    queue.current = operation;
    return operation.then(() => {
      if (!audioSaveFailed) setStorageAvailable(true);
      if (sequence === saveSequence.current) setSaveState("saved");
    }, () => {
      setStorageAvailable(false);
      setSaveState("failed");
      throw new Error("Meeting draft could not be saved.");
    });
  }

  useEffect(() => {
    let active = true;
    listDrafts().then((drafts) => {
      if (!active) return;
      setRecovery(drafts.length ? drafts : null);
      setDraftId(crypto.randomUUID());
      setInitializing(false);
    }, () => {
      if (!active) return;
      setStorageAvailable(false);
      setSaveState("failed");
      setDraftId(crypto.randomUUID());
      setInitializing(false);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (initializing || recovery || submitted.current || !snapshot.current) return;
    const draft = snapshot.current;
    if (!draft.customer && !draft.project && !draft.transcript && !draft.asked.length && !draft.step) return;
    void persist(draft).catch(() => {});
  // Persist the complete snapshot whenever meeting content changes.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initializing, recovery, draftId, customer, project, market, startDate, lang, step, asked, source, transcript, transcribedRecordings]);

  useEffect(() => {
    if (!draftId || initializing || recovery || !storageAvailable) return;
    listRecordings(draftId).then(setRecordings, () => {
      setStorageAvailable(false);
      setSaveState("failed");
    });
  }, [draftId, initializing, recovery, storageAvailable]);

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);

  const protectMeeting = !!step || transcribing || savingAudio || recordingState !== "idle";
  useEffect(() => {
    if (!protectMeeting || submittedRun) return;
    const warning = (event: BeforeUnloadEvent) => {
      if (allowNavigation.current) return;
      event.preventDefault();
      event.returnValue = "";
    };
    const links = (event: MouseEvent) => {
      const link = (event.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!link || link.target === "_blank" || link.hasAttribute("download") || event.metaKey || event.ctrlKey ||
          (link.origin === location.origin && link.pathname === location.pathname) || allowNavigation.current) return;
      if (!window.confirm("Leave this meeting? Recording will stop. Saved meeting content stays on this device.")) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", warning);
    document.addEventListener("click", links, true);
    history.pushState(history.state, "", location.href);
    const back = () => {
      if (allowNavigation.current) return;
      if (window.confirm("Leave this meeting? Recording will stop. Saved meeting content stays on this device.")) {
        allowNavigation.current = true;
        history.back();
      } else {
        history.pushState(history.state, "", location.href);
      }
    };
    window.addEventListener("popstate", back);
    return () => {
      window.removeEventListener("beforeunload", warning);
      window.removeEventListener("popstate", back);
      document.removeEventListener("click", links, true);
    };
  }, [protectMeeting, submittedRun]);

  function restore(draft: MeetingDraft) {
    setDraftId(draft.id);
    setCustomer(draft.customer); setProject(draft.project); setMarket(draft.market); setMarketEdited(true);
    setStartDate(draft.startDate); setLang(draft.lang); setLangEdited(true); setStep(draft.step);
    setAsked(draft.asked); setSource(draft.source); setTranscript(draft.transcript);
    setTranscribedRecordings(draft.transcribedRecordings);
    setRecovery(null);
    setSaveState("saved");
  }

  async function discard(id: string) {
    try {
      await deleteDraft(id);
      setRecovery((old) => old ? (old.filter((draft) => draft.id !== id).length ? old.filter((draft) => draft.id !== id) : null) : null);
    } catch {
      setStorageAvailable(false);
      setSaveState("failed");
    }
  }

  const toggle = (id: string) => setAsked((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]));
  const words = transcript.trim() ? transcript.trim().split(/\s+/).length : 0;
  const guide = { lang, onLang: chooseLang, asked, onToggle: toggle };

  async function transcribe(audio: Blob, name: string, recordingId: string) {
    if (transcribingRef.current || transcribedRecordings.includes(recordingId)) return;
    transcribingRef.current = true;
    setTranscribing(true);
    setError("");
    try {
      setTranscriptionProgress(null);
      const result = await transcribeSegments(audioSegments(audio, name), async (segment) => {
        const form = new FormData();
        form.set("audio", segment);
        return api<{ transcript: string }>("/transcriptions", { method: "POST", body: form });
      }, (index, total) => setTranscriptionProgress({ index, total }));
      if (!snapshot.current) throw new Error("Missing draft");
      const current = snapshot.current;
      const text = current.transcript.trim() ? `${current.transcript}\n${result}` : result;
      const ids = [...current.transcribedRecordings, recordingId];
      const next = { ...current, transcript: text, transcribedRecordings: ids, updatedAt: Date.now() };
      snapshot.current = next;
      setTranscript(text);
      setTranscribedRecordings(ids);
      await persist(next);
    } catch (error) {
      const detail = error instanceof Error ? error.message : "Transcription or saving failed.";
      setError(detail + " Your saved audio is still available. Check the transcript before retrying.");
    } finally {
      setTranscriptionProgress(null);
      transcribingRef.current = false;
      setTranscribing(false);
    }
  }

  async function confirmAndOpen(runId: string, expectedTranscript: string, localDraftId: string) {
    await queue.current.catch(() => {});
    try {
      const confirmed = await api<unknown>(`/runs/${encodeURIComponent(runId)}`);
      if (!confirmsTranscript(confirmed, runId, expectedTranscript)) throw new Error("Run input not confirmed");
    } catch {
      setError("The run started, but its saved transcript could not be confirmed. The local draft and audio have been kept.");
      setStarting(false);
      return;
    }
    try {
      await deleteDraft(localDraftId);
    } catch {
      setError("The run started, but the local draft could not be removed. Open the run, then discard the draft on this device.");
      setStarting(false);
      return;
    }
    allowNavigation.current = true;
    router.push(`/runs/${runId}`);
  }

  async function start() {
    if (starting || transcribing || savingAudio || recordingState !== "idle" || !storageAvailable || audioSaveFailed || unsavedAudio || submittedRun) return;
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
      if (!snapshot.current) throw new Error("Missing draft");
      await persist(snapshot.current);
      const { run_id } = await api<{ run_id: string }>("/runs", {
        method: "POST", headers: { "Idempotency-Key": draftId }, body: form,
      });
      submitted.current = true;
      setSubmittedRun(run_id);
      await confirmAndOpen(run_id, transcript, draftId);
    } catch {
      setError("The run could not be confirmed or the meeting could not be saved. Your local draft is still here. Check All runs before changing the meeting and trying again.");
      setStarting(false);
    }
  }

  async function refreshRecordings() {
    try {
      setRecordings(await listRecordings(draftId));
    } catch {
      setStorageAvailable(false);
      setSaveState("failed");
    }
  }

  async function upload(file: File) {
    if (savingAudioRef.current || transcribingRef.current || recordingState !== "idle") return;
    savingAudioRef.current = true;
    setSavingAudio(true);
    const id = crypto.randomUUID();
    try {
      if (!snapshot.current) throw new Error("Missing draft");
      await persist(snapshot.current);
      await createRecording({ id, draftId, mimeType: file.type, createdAt: Date.now() });
      await appendRecordingChunk(draftId, id, 0, file);
      await refreshRecordings();
      await transcribe(file, file.name, id);
    } catch {
      setStorageAvailable(false);
      setSaveState("failed");
      setError("Audio could not be saved. Keep the original file and check browser storage before trying again.");
    } finally {
      savingAudioRef.current = false;
      setSavingAudio(false);
    }
  }

  async function saveAudioAgain() {
    if (!unsavedAudio || savingAudioRef.current || !snapshot.current) return;
    savingAudioRef.current = true;
    setSavingAudio(true);
    const id = crypto.randomUUID();
    try {
      await persist(snapshot.current);
      await createRecording({ id, draftId, mimeType: unsavedAudio.type, createdAt: Date.now() });
      await appendRecordingChunk(draftId, id, 0, unsavedAudio);
      setAudioSaveFailed(false);
      setStorageAvailable(true);
      setUnsavedAudio(null);
      setError("");
      await refreshRecordings();
      await transcribe(unsavedAudio, "meeting.wav", id);
    } catch {
      setSaveState("failed");
      setError("Audio still could not be saved. Keep this page open and download it.");
    } finally {
      savingAudioRef.current = false;
      setSavingAudio(false);
    }
  }

  async function useRecording(recording: MeetingRecording, action: "listen" | "transcribe") {
    try {
      const audio = await loadRecording(draftId, recording.id);
      if (action === "listen") setAudioUrl(URL.createObjectURL(audio));
      else await transcribe(audio, audio.type === "audio/wav" ? "meeting.wav" : "meeting.webm", recording.id);
    } catch {
      setError("Saved audio could not be reconstructed. The available recording segments remain on this device.");
    }
  }

  async function discardCurrent() {
    if (!window.confirm("Discard this local meeting and all saved audio? This cannot be undone.")) return;
    setStarting(true);
    submitted.current = true;
    try {
      await queue.current.catch(() => {});
      await deleteDraft(draftId);
      allowNavigation.current = true;
      router.push("/workspace");
    } catch {
      submitted.current = false;
      setSaveState("failed");
      setError("The local meeting could not be discarded. Check browser storage and try again.");
      setStarting(false);
    }
  }

  if (initializing) return <p role="status">Checking for saved meetings…</p>;
  if (recovery) return (
    <section className="space-y-4" aria-labelledby="recover-meeting">
      <h1 id="recover-meeting">Unfinished meetings on this device</h1>
      <p>These drafts stay in this browser until you submit or discard them. Recording cannot continue after the browser has stopped it. Recover a draft to review its saved transcript and any available audio segments.</p>
      {recovery.map((draft) => (
        <div className="card space-y-3" key={draft.id}>
          <p className="font-medium">{draft.customer || "Unnamed customer"} · {draft.project || "Unnamed project"}</p>
          <p className="help">Last saved {new Date(draft.updatedAt).toLocaleString()}. {draft.transcript ? "Transcript saved." : "No transcript saved."} Audio availability can be checked after recovery.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => restore(draft)}>Recover meeting</button>
            <button type="button" className="secondary" onClick={() => {
              if (window.confirm("Discard this local draft and all of its saved audio? This cannot be undone.")) void discard(draft.id);
            }}>Discard draft</button>
          </div>
        </div>
      ))}
      {saveState === "failed" && <p role="alert">Browser storage is unavailable. The draft could not be discarded.</p>}
      <button type="button" className="secondary" onClick={() => setRecovery(null)}>Start a new meeting instead</button>
    </section>
  );

  return (
    <div className="space-y-6">
      <header className="space-y-4">
        <h1 className="!text-3xl text-balance">{TITLES[step]}</h1>
        <Stepper steps={STEPS} current={step} onGo={(next) => {
          if (recordingState === "idle" && !transcribing && !savingAudio && !starting && !submittedRun) setStep(next);
        }} />
        <p role="status" className="help">
          {saveState === "saving" ? "Saving meeting on this device…" : saveState === "saved" ? "Meeting saved on this device." : saveState === "failed" ? "Meeting could not be saved. Keep this page open and check browser storage." : "Meeting content is saved on this device as you work."}
        </p>
        <p className="help">Drafts and audio remain in this browser until submitted or discarded. Anyone using this browser profile may access them; the browser may also remove stored data.</p>
        {(saveState === "failed" || audioSaveFailed) && <div role="alert" className="space-y-2">
          <p>Browser storage is unavailable or full, or audio capture was interrupted. Recording and submission are disabled until saving works. Browser data can also be removed by the browser or device owner.</p>
          {!unsavedAudio && recordingState === "idle" && !savingAudio && <button type="button" className="secondary" onClick={() => {
            if (snapshot.current) void persist(snapshot.current).then(() => { setAudioSaveFailed(false); setStorageAvailable(true); }, () => {});
          }}>Retry saving meeting</button>}
        </div>}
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
      <div hidden={step !== 1}>
        <div className="mb-4 flex gap-2 lg:hidden" role="group" aria-label="Meeting view">
          <button type="button" className={activePanel === "transcript" ? "" : "secondary"} aria-pressed={activePanel === "transcript"} onClick={() => setActivePanel("transcript")}>Transcript and recording</button>
          <button type="button" className={activePanel === "guide" ? "" : "secondary"} aria-pressed={activePanel === "guide"} onClick={() => setActivePanel("guide")}>Interview guide ({asked.length}/21)</button>
        </div>
        {activePanel === "guide" && recordingState !== "idle" && <p role="status" className="mb-3 lg:hidden">Recording {recordingState === "paused" ? "paused" : "in progress"} · <span role="timer" aria-live="off">{clock(recordingSeconds)}</span>. Switch back for recording controls.</p>}
        <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <section aria-label="Add the meeting" className={`${activePanel === "guide" ? "hidden lg:block" : ""} space-y-4`}>
          <div role="group" aria-label="How to add the meeting" className="grid gap-2 sm:grid-cols-3">
            {SOURCES.map((item) => (
              <button key={item.id} type="button" aria-pressed={source === item.id} aria-controls="source-panel" className="tab" onClick={() => setSource(item.id)}>
                <strong className="block">{item.title}</strong>
                <span className="text-sm">{item.text}</span>
              </button>
            ))}
          </div>
          <div id="source-panel" className="panel space-y-3">
            <div hidden={source !== "record"}>
              <Recorder draftId={draftId} prepare={() => snapshot.current ? persist(snapshot.current) : Promise.reject(new Error("Missing draft"))}
                disabled={transcribing || savingAudio || !storageAvailable || audioSaveFailed} onStateChange={setRecordingState} onElapsed={setRecordingSeconds}
                onPersistenceError={() => { setAudioSaveFailed(true); setStorageAvailable(false); setSaveState("failed"); }}
                onRecorded={(audio, id, saved) => {
                  if (!audio.size) {
                    setError("No audio was captured. Check the microphone and try again.");
                    return;
                  }
                  if (!saved) {
                    setAudioSaveFailed(true);
                    setStorageAvailable(false);
                    setSaveState("failed");
                    setUnsavedAudio(audio);
                    setError("This recording was interrupted or could not be fully saved. Keep this page open and download the audio now.");
                    return;
                  }
                  void refreshRecordings();
                  void transcribe(audio, "meeting.wav", id);
                }} />
            </div>
            {source === "upload" && (
              <label className="block">
                Audio file
                <input type="file" accept="audio/*" className="mt-1 block w-full" disabled={transcribing || savingAudio || recordingState !== "idle" || !storageAvailable || audioSaveFailed}
                  onChange={(e) => { if (e.target.files?.[0]) void upload(e.target.files[0]); }} />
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
            {transcribing && <p role="status" className="font-medium text-accent">{transcriptionProgress ? `Transcribing segment ${transcriptionProgress.index} of ${transcriptionProgress.total}…` : "Preparing audio for transcription…"}</p>}
          </div>
          {unsavedAudio && <div role="alert" className="card space-y-2">
            <p>This audio is only in memory and will be lost if the page closes.</p>
            <button type="button" className="secondary" disabled={savingAudio} onClick={() => void saveAudioAgain()}>Save and transcribe recovered audio</button>
            <button type="button" className="secondary" onClick={() => {
              const url = URL.createObjectURL(unsavedAudio);
              const link = document.createElement("a");
              link.href = url; link.download = "meeting-recording.wav"; link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            }}>Download unsaved audio</button>
          </div>}
          {recordings.length > 0 && <section aria-label="Saved recordings" className="card space-y-3">
            <h2>Saved audio</h2>
            <p className="help">Saved segments remain on this device until this draft is submitted or discarded. Interrupted recordings may not be playable; check before relying on them.</p>
            {recordings.map((recording, index) => <div key={recording.id} className="flex flex-wrap items-center gap-2">
              <span>Recording {index + 1} {transcribedRecordings.includes(recording.id) ? (saveState === "saved" ? "· transcribed and saved" : "· transcript awaiting save") : "· not yet transcribed"}</span>
              <button type="button" className="secondary" onClick={() => void useRecording(recording, "listen")}>Listen</button>
              {!transcribedRecordings.includes(recording.id) && <button type="button" className="secondary" disabled={transcribing} onClick={() => void useRecording(recording, "transcribe")}>Transcribe or retry</button>}
            </div>)}
            {audioUrl && <audio controls src={audioUrl} aria-label="Saved recording playback" />}
          </section>}
          {error && step === 1 && <p role="alert" className="border-l-4 border-record bg-red-50 p-3 text-[#121a33]">{error}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="secondary" disabled={recordingState !== "idle" || transcribing || savingAudio} onClick={() => setStep(0)}>Back</button>
            <button type="button" disabled={!words || transcribing || savingAudio || recordingState !== "idle"} onClick={() => { setError(""); setStep(2); }}>Continue to check</button>
            <span role="status" className="help">{words ? `Transcript ready: ${words} words.` : "Nothing added yet."}</span>
          </div>
        </section>
        <aside aria-label="Interview guide" className={`${activePanel === "transcript" ? "hidden lg:block" : ""} space-y-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto`}>
          <h2>Interview guide</h2>
          <DiscoveryGuide {...guide} name="meeting" open={false} />
        </aside>
        </div>
      </div>

      {step === 2 && (
        <div className="space-y-6">
          <section className="space-y-2">
            <h2>Check the transcript</h2>
            <p className="help">Correct names, numbers and anything misheard. The agents only know what is written here.</p>
            <textarea aria-label="Transcript" rows={14} className="w-full" disabled={starting || !!submittedRun} value={transcript} onChange={(e) => setTranscript(e.target.value)} />
          </section>
          <details className="card">
            <summary className="font-semibold">Interview guide ({asked.length}/21)</summary>
            <div className="mt-4"><DiscoveryGuide {...guide} name="review" open={false} /></div>
          </details>
          <section aria-label="Summary" className="card">
            <div className="flex items-start justify-between gap-3">
              <dl className="grid gap-x-8 gap-y-1 sm:grid-cols-2">
                <div><dt className="help">Customer</dt><dd className="font-medium">{customer}</dd></div>
                <div><dt className="help">Project</dt><dd className="font-medium">{project}</dd></div>
                <div><dt className="help">Market</dt><dd>{MARKETS[market]}</dd></div>
                <div><dt className="help">Project start</dt><dd>{startDate || "Next Monday"}</dd></div>
              </dl>
              <button type="button" className="secondary" disabled={starting || !!submittedRun} onClick={() => setStep(0)}>Edit</button>
            </div>
          </section>
          {error && <p role="alert" className="border-l-4 border-record bg-red-50 p-3 text-[#121a33]">{error}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className="secondary" disabled={starting || !!submittedRun} onClick={() => setStep(1)}>Back</button>
            <button type="button" disabled={starting || transcribing || !storageAvailable || audioSaveFailed || !!unsavedAudio || !!submittedRun} onClick={start}>{starting ? "Starting…" : "Start the run"}</button>
            {submittedRun && <>
              <a className="underline" href={`/runs/${submittedRun}`}>Open started run</a>
              <button type="button" className="secondary" disabled={starting} onClick={() => {
                setStarting(true);
                setError("");
                void confirmAndOpen(submittedRun, transcript, draftId);
              }}>Retry confirmation</button>
            </>}
            <span className="help">A run takes about a minute. You can follow each step on the next page.</span>
          </div>
        </div>
      )}
      {!submittedRun && <div className="border-t border-line pt-4">
        <button type="button" className="secondary" disabled={starting || transcribing || savingAudio || recordingState !== "idle"} onClick={() => void discardCurrent()}>Discard local meeting</button>
      </div>}
    </div>
  );
}

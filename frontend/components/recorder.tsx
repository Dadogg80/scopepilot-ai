"use client";

import { useEffect, useRef, useState } from "react";
import { appendRecordingChunk, createRecording, pcmWav } from "@/lib/meeting-drafts";

export type RecordingState = "idle" | "recording" | "paused";

export function clock(seconds: number): string {
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

// PCM checkpoints are independently recoverable as WAV, even if the browser terminates.
const PROCESSOR = `
class MeetingCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new ArrayBuffer(Math.round(sampleRate * 2) * 2);
    this.view = new DataView(this.buffer);
    this.position = 0;
    this.paused = false;
    this.port.onmessage = ({ data }) => {
      if (data === "pause") { this.flush(); this.paused = true; }
      if (data === "resume") this.paused = false;
      if (data === "stop") { this.flush(); this.paused = true; this.port.postMessage({ type: "stopped" }); }
    };
  }
  flush() {
    if (!this.position) return;
    const bytes = this.buffer.slice(0, this.position);
    this.port.postMessage({ type: "chunk", bytes }, [bytes]);
    this.position = 0;
  }
  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!this.paused && samples) {
      for (const sample of samples) {
        const value = Math.max(-1, Math.min(1, sample));
        this.view.setInt16(this.position, value < 0 ? value * 32768 : value * 32767, true);
        this.position += 2;
        if (this.position === this.buffer.byteLength) this.flush();
      }
    }
    return true;
  }
}
registerProcessor("meeting-capture", MeetingCapture);
`;

type Capture = {
  context: AudioContext;
  stream: MediaStream;
  node: AudioWorkletNode;
  stop: () => void;
};

/** Audio remains local until the owner requests transcription. */
export function Recorder({ draftId, prepare, onRecorded, onStateChange, onElapsed, onPersistenceError, disabled }: {
  draftId: string;
  prepare: () => Promise<void>;
  onRecorded: (audio: Blob, recordingId: string, saved: boolean) => void;
  onStateChange: (state: RecordingState) => void;
  onElapsed?: (seconds: number) => void;
  onPersistenceError: () => void;
  disabled: boolean;
}) {
  const [consent, setConsent] = useState(false);
  const [state, setState] = useState<RecordingState>("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [checkpoint, setCheckpoint] = useState<"waiting" | "saving" | "saved" | "failed">("waiting");
  const capture = useRef<Capture | null>(null);
  const startingRef = useRef(false);
  const elapsed = useRef(0);
  const resumedAt = useRef(0);
  const callbacks = useRef({ onRecorded, onStateChange, onPersistenceError });
  callbacks.current = { onRecorded, onStateChange, onPersistenceError };

  useEffect(() => { onElapsed?.(seconds); }, [onElapsed, seconds]);

  function changeState(next: RecordingState) {
    setState(next);
    callbacks.current.onStateChange(next);
  }

  useEffect(() => {
    if (state !== "recording") return;
    const timer = setInterval(() => setSeconds(Math.floor((elapsed.current + Date.now() - resumedAt.current) / 1000)), 250);
    return () => clearInterval(timer);
  }, [state]);

  useEffect(() => () => {
    const active = capture.current;
    if (!active) return;
    active.node.port.postMessage("stop");
    active.stream.getTracks().forEach((track) => track.stop());
    void active.context.close();
  }, []);

  async function start() {
    if (startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    setError("");
    let stream: MediaStream | undefined;
    let context: AudioContext | undefined;
    try {
      await prepare();
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      context = new AudioContext();
      if (!context.audioWorklet || typeof AudioWorkletNode === "undefined") {
        throw new Error("Audio checkpointing is unavailable");
      }
      const moduleUrl = URL.createObjectURL(new Blob([PROCESSOR], { type: "application/javascript" }));
      try {
        await context.audioWorklet.addModule(moduleUrl);
      } finally {
        URL.revokeObjectURL(moduleUrl);
      }
      const recordingId = crypto.randomUUID();
      try {
        await createRecording({ id: recordingId, draftId, mimeType: `audio/x-pcm;rate=${context.sampleRate}`, createdAt: Date.now() });
      } catch (problem) {
        callbacks.current.onPersistenceError();
        throw problem;
      }
      const node = new AudioWorkletNode(context, "meeting-capture");
      const input = context.createMediaStreamSource(stream);
      const mute = context.createGain();
      mute.gain.value = 0;
      input.connect(node).connect(mute).connect(context.destination);
      await context.resume();

      const parts: Blob[] = [];
      let writes = Promise.resolve();
      let saved = true;
      let index = 0;
      let stopRequested = false;
      let finalized = false;
      let stopTimer: ReturnType<typeof setTimeout> | undefined;
      const activeContext = context;
      const activeStream = stream;
      async function finish() {
        if (finalized) return;
        finalized = true;
        clearTimeout(stopTimer);
        await writes;
        activeStream.getTracks().forEach((track) => track.stop());
        try {
          await activeContext.close();
        } catch {
          setError("Audio capture stopped, but the audio device could not be released cleanly.");
        }
        capture.current = null;
        setStopping(false);
        changeState("idle");
        const audio = parts.length ? pcmWav(parts, activeContext.sampleRate) : new Blob([], { type: "audio/wav" });
        callbacks.current.onRecorded(audio, recordingId, saved && parts.length > 0);
      }
      node.port.onmessage = (event: MessageEvent<{ type: string; bytes?: ArrayBuffer }>) => {
        if (event.data.type === "chunk" && event.data.bytes?.byteLength) {
          const chunk = new Blob([event.data.bytes]);
          parts.push(chunk);
          const chunkIndex = index++;
          if (saved) setCheckpoint("saving");
          writes = writes.then(() => appendRecordingChunk(draftId, recordingId, chunkIndex, chunk)).then(() => {
            if (saved && index === chunkIndex + 1) setCheckpoint("saved");
          }).catch(() => {
            saved = false;
            setCheckpoint("failed");
            callbacks.current.onPersistenceError();
          });
        }
        if (event.data.type === "stopped" && stopRequested) {
          void finish();
        }
      };
      node.onprocessorerror = () => {
        saved = false;
        setCheckpoint("failed");
        callbacks.current.onPersistenceError();
        setError("Audio capture stopped unexpectedly. Saved checkpoints may still be recoverable.");
        capture.current?.stop();
      };
      capture.current = {
        context: activeContext, stream: activeStream, node,
        stop: () => {
          if (stopRequested) return;
          stopRequested = true;
          setStopping(true);
          node.port.postMessage("stop");
          stopTimer = setTimeout(() => {
            saved = false;
            setCheckpoint("failed");
            callbacks.current.onPersistenceError();
            void finish();
          }, 3000);
        },
      };
      activeContext.onstatechange = () => {
        if (activeContext.state !== "running" && !stopRequested && capture.current) {
          saved = false;
          setCheckpoint("failed");
          callbacks.current.onPersistenceError();
          setError("Audio capture was interrupted. Saved checkpoints may still be recoverable.");
          capture.current.stop();
        }
      };
      activeStream.getAudioTracks().forEach((track) => track.addEventListener("ended", () => {
        if (stopRequested || !capture.current) return;
        saved = false;
        setCheckpoint("failed");
        callbacks.current.onPersistenceError();
        setError("The microphone stopped. Saved checkpoints may still be recoverable.");
        capture.current.stop();
      }));
      elapsed.current = 0;
      resumedAt.current = Date.now();
      setSeconds(0);
      setCheckpoint("waiting");
      changeState("recording");
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      if (context && context.state !== "closed") await context.close();
      setError("Recording could not start safely. Check microphone permission and browser storage, or upload audio instead.");
    } finally {
      startingRef.current = false;
      setStarting(false);
    }
  }

  function togglePause() {
    const active = capture.current;
    if (!active) return;
    if (state === "recording") {
      elapsed.current += Date.now() - resumedAt.current;
      setSeconds(Math.floor(elapsed.current / 1000));
      active.node.port.postMessage("pause");
      changeState("paused");
    } else {
      resumedAt.current = Date.now();
      active.node.port.postMessage("resume");
      changeState("recording");
    }
  }

  return (
    <div className="space-y-4">
      <label className="flex items-start gap-3">
        <input type="checkbox" className="mt-1" checked={consent} disabled={state !== "idle" || starting} onChange={(e) => setConsent(e.target.checked)} />
        <span>Everyone in the conversation has agreed to be recorded.</span>
      </label>
      <div className="flex flex-wrap items-center gap-3">
        {state === "idle" ? (
          <button type="button" className="record" onClick={start} disabled={!consent || disabled || starting}>{starting ? "Starting recording…" : "Start recording"}</button>
        ) : (
          <>
            <button type="button" className="secondary" disabled={stopping} onClick={togglePause}>{state === "paused" ? "Resume" : "Pause"}</button>
            <button type="button" className="record" disabled={stopping} onClick={() => capture.current?.stop()}>{stopping ? "Saving audio…" : "Stop and transcribe"}</button>
          </>
        )}
        <span role="timer" className="text-2xl tabular-nums">
          {state === "recording" && <span className="mr-2 inline-block size-3 animate-pulse rounded-full bg-record motion-reduce:animate-none" />}
          {clock(seconds)}
        </span>
        <span role="status">{state === "recording" ? "Recording" : state === "paused" ? "Recording paused" : "Not recording"}</span>
      </div>
      {!consent && <p className="help">Tick the consent box to enable recording.</p>}
      {state !== "idle" && <p role="status" className="help">
        {checkpoint === "waiting" ? "Waiting for the first audio checkpoint." : checkpoint === "saving" ? "Saving audio checkpoint…" : checkpoint === "saved" ? "Audio checkpoint saved on this device." : "Audio could not be saved; stop and download the recording."}
      </p>}
      {error && <p role="alert" className="text-record">{error}</p>}
    </div>
  );
}

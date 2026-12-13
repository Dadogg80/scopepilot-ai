"use client";

import { useEffect, useRef, useState } from "react";

type State = "idle" | "recording" | "paused";

export function clock(seconds: number): string {
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Records in the browser. Nothing leaves the machine until the recording is transcribed. */
export function Recorder({ onRecorded, disabled }: { onRecorded: (audio: Blob) => void; disabled: boolean }) {
  const [consent, setConsent] = useState(false);
  const [state, setState] = useState<State>("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);

  useEffect(() => {
    if (state !== "recording") return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [state]);

  // Release the microphone if the page is left during a recording.
  useEffect(() => () => {
    const active = recorder.current;
    if (active && active.state !== "inactive") {
      active.onstop = null;
      active.stop();
      active.stream.getTracks().forEach((track) => track.stop());
    }
  }, []);

  async function start() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const next = new MediaRecorder(stream);
      const parts: Blob[] = [];
      next.ondataavailable = (event) => parts.push(event.data);
      next.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        setState("idle");
        onRecorded(new Blob(parts, { type: next.mimeType }));
      };
      recorder.current = next;
      next.start();
      setSeconds(0);
      setState("recording");
    } catch {
      setError("The microphone is not available. Allow microphone access in the browser and try again.");
    }
  }

  function togglePause() {
    if (state === "recording") {
      recorder.current?.pause();
      setState("paused");
    } else {
      recorder.current?.resume();
      setState("recording");
    }
  }

  return (
    <div className="space-y-4">
      <label className="flex items-start gap-3">
        <input type="checkbox" className="mt-1" checked={consent} disabled={state !== "idle"} onChange={(e) => setConsent(e.target.checked)} />
        <span>Everyone in the conversation has agreed to be recorded.</span>
      </label>
      <div className="flex flex-wrap items-center gap-3">
        {state === "idle" ? (
          <button type="button" className="record" onClick={start} disabled={!consent || disabled}>Start recording</button>
        ) : (
          <>
            <button type="button" className="secondary" onClick={togglePause}>{state === "paused" ? "Resume" : "Pause"}</button>
            <button type="button" className="record" onClick={() => recorder.current?.stop()}>Stop and transcribe</button>
          </>
        )}
        <span role="timer" className="text-2xl tabular-nums">
          {state === "recording" && <span className="mr-2 inline-block size-3 animate-pulse rounded-full bg-record motion-reduce:animate-none" />}
          {clock(seconds)}
        </span>
      </div>
      {!consent && <p className="help">Tick the consent box to enable recording.</p>}
      {error && <p role="alert" className="text-record">{error}</p>}
    </div>
  );
}

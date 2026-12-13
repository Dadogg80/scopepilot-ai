import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { runInNewContext } from "node:vm";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Recorder } from "./recorder";
import * as storage from "@/lib/meeting-drafts";

vi.mock("@/lib/meeting-drafts", async (importOriginal) => ({
  ...await importOriginal<typeof import("@/lib/meeting-drafts")>(),
  createRecording: vi.fn(),
  appendRecordingChunk: vi.fn(),
  deleteDraft: vi.fn(),
}));

type WorkletMessage = { type: string; bytes?: ArrayBuffer };

function setup() {
  const stopTrack = vi.fn();
  const track = Object.assign(new EventTarget(), { stop: stopTrack });
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  const getUserMedia = vi.fn().mockResolvedValue(stream);
  const addModule = vi.fn().mockResolvedValue(undefined);
  const close = vi.fn().mockResolvedValue(undefined);
  const resume = vi.fn().mockResolvedValue(undefined);
  const gain = { gain: { value: 1 }, connect: vi.fn() };
  const input = { connect: vi.fn() };
  let context: MockContext | undefined;
  let node: MockNode | undefined;
  let moduleBlob: Blob | undefined;

  class MockContext {
    sampleRate = 48000;
    state = "running";
    destination = {};
    audioWorklet = { addModule };
    onstatechange: (() => void) | null = null;
    createMediaStreamSource = vi.fn(() => input);
    createGain = vi.fn(() => gain);
    resume = resume;
    close = close;
    constructor() { context = this; }
  }
  class MockNode {
    port = {
      onmessage: null as ((event: { data: WorkletMessage }) => void) | null,
      postMessage: vi.fn(),
    };
    onprocessorerror: (() => void) | null = null;
    connect = vi.fn(() => gain);
    constructor(public context: MockContext, public name: string) {
      node = this;
      input.connect.mockReturnValue(this);
    }
  }
  const BaseURL = URL;
  class MockURL extends BaseURL {
    static createObjectURL = vi.fn((blob: Blob) => { moduleBlob = blob; return "blob:processor"; });
    static revokeObjectURL = vi.fn();
  }
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
  vi.stubGlobal("AudioContext", MockContext);
  vi.stubGlobal("AudioWorkletNode", MockNode);
  vi.stubGlobal("URL", MockURL);
  const props = {
    draftId: "draft-1",
    prepare: vi.fn().mockResolvedValue(undefined),
    onRecorded: vi.fn(),
    onStateChange: vi.fn(),
    onPersistenceError: vi.fn(),
    disabled: false,
  };
  render(<Recorder {...props} />);
  const start = async () => {
    fireEvent.click(screen.getByLabelText(/agreed to be recorded/));
    fireEvent.click(screen.getByRole("button", { name: "Start recording" }));
    await screen.findByRole("button", { name: "Stop and transcribe" });
  };
  const send = (data: WorkletMessage) => {
    act(() => node?.port.onmessage?.({ data }));
  };
  return {
    props, start, send, getUserMedia, addModule, stopTrack, track, close, resume, gain,
    get node() { return node!; },
    get context() { return context!; },
    get moduleBlob() { return moduleBlob!; },
    MockURL,
  };
}

function blobText(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

function blobBytes(blob: Blob): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(blob);
  });
}

beforeEach(() => {
  vi.mocked(storage.createRecording).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.appendRecordingChunk).mockReset().mockResolvedValue(undefined);
  vi.mocked(storage.deleteDraft).mockReset().mockResolvedValue(undefined);
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("requires consent before preparing or requesting the microphone", () => {
  const h = setup();
  const start = screen.getByRole("button", { name: "Start recording" }) as HTMLButtonElement;
  expect(start.disabled).toBe(true);
  fireEvent.click(start);
  expect(h.props.prepare).not.toHaveBeenCalled();
  expect(h.getUserMedia).not.toHaveBeenCalled();
  fireEvent.click(screen.getByLabelText(/agreed to be recorded/));
  expect(start.disabled).toBe(false);
});

test("configures the processor and emits a PCM checkpoint after two seconds", async () => {
  const h = setup();
  await h.start();
  expect(h.props.prepare).toHaveBeenCalledOnce();
  expect(h.getUserMedia).toHaveBeenCalledWith({ audio: true });
  expect(h.addModule).toHaveBeenCalledWith("blob:processor");
  expect(h.MockURL.revokeObjectURL).toHaveBeenCalledWith("blob:processor");
  expect(h.node.name).toBe("meeting-capture");
  expect(h.gain.gain.value).toBe(0);
  expect(storage.createRecording).toHaveBeenCalledWith(expect.objectContaining({
    draftId: "draft-1", mimeType: "audio/x-pcm;rate=48000",
  }));
  expect(h.props.onStateChange).toHaveBeenCalledWith("recording");

  // Execute the actual generated worklet with a low sample rate, so 8 samples equal 2 seconds.
  const source = await blobText(h.moduleBlob);
  const postMessage = vi.fn();
  class ProcessorBase {
    port = { onmessage: null as ((event: { data: string }) => void) | null, postMessage };
  }
  type Processor = ProcessorBase & { process: (inputs: Float32Array[][]) => boolean };
  let ProcessorClass!: new () => Processor;
  runInNewContext(source, {
    AudioWorkletProcessor: ProcessorBase,
    sampleRate: 4,
    registerProcessor: (name: string, value: new () => Processor) => {
      expect(name).toBe("meeting-capture");
      ProcessorClass = value;
    },
  });
  const processor = new ProcessorClass();
  processor.process([[new Float32Array([0, 0, 0, 0, 0, 0, 0])]]);
  expect(postMessage).not.toHaveBeenCalled();
  processor.process([[new Float32Array([0.5])]]);
  expect(postMessage).toHaveBeenCalledOnce();
  const checkpoint = postMessage.mock.calls[0][0] as WorkletMessage;
  expect(checkpoint.type).toBe("chunk");
  expect(checkpoint.bytes?.byteLength).toBe(16);
  expect(new DataView(checkpoint.bytes!).getInt16(14, true)).toBe(16383);
  processor.process([[new Float32Array([-1])]]);
  processor.port.onmessage?.({ data: "pause" });
  expect(postMessage).toHaveBeenCalledTimes(2);
  expect(new DataView((postMessage.mock.calls[1][0] as WorkletMessage).bytes!).getInt16(0, true)).toBe(-32768);
  processor.process([[new Float32Array([1])]]);
  expect(postMessage).toHaveBeenCalledTimes(2);
  processor.port.onmessage?.({ data: "resume" });
  processor.process([[new Float32Array([1])]]);
  processor.port.onmessage?.({ data: "stop" });
  expect(postMessage).toHaveBeenCalledTimes(4);
  expect(new DataView((postMessage.mock.calls[2][0] as WorkletMessage).bytes!).getInt16(0, true)).toBe(32767);
  expect(postMessage.mock.calls[3][0]).toEqual({ type: "stopped" });
});

test("shows a checkpoint as saved only after its storage transaction resolves", async () => {
  let commit!: () => void;
  vi.mocked(storage.appendRecordingChunk).mockReturnValueOnce(new Promise((resolve) => { commit = resolve; }));
  const h = setup();
  await h.start();
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  await waitFor(() => expect(storage.appendRecordingChunk).toHaveBeenCalledOnce());
  expect(screen.getByText("Saving audio checkpoint…")).toBeTruthy();
  expect(screen.queryByText("Audio checkpoint saved on this device.")).toBeNull();
  expect(storage.appendRecordingChunk).toHaveBeenCalledWith("draft-1", expect.any(String), 0, expect.any(Blob));
  await act(async () => { commit(); });
  expect(screen.getByText("Audio checkpoint saved on this device.")).toBeTruthy();
});

test("reports checkpoint write failures without deleting audio", async () => {
  vi.mocked(storage.appendRecordingChunk).mockRejectedValueOnce(new Error("quota"));
  const h = setup();
  await h.start();
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  expect(await screen.findByText("Audio could not be saved; stop and download the recording.")).toBeTruthy();
  expect(h.props.onPersistenceError).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" }));
  h.send({ type: "stopped" });
  await waitFor(() => expect(h.props.onRecorded).toHaveBeenCalledOnce());
  expect(h.props.onRecorded.mock.calls[0][2]).toBe(false);
  expect((h.props.onRecorded.mock.calls[0][0] as Blob).type).toBe("audio/wav");
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("pause and resume signal the worklet; stop waits for segments to commit", async () => {
  let commit!: () => void;
  vi.mocked(storage.appendRecordingChunk).mockReturnValueOnce(new Promise((resolve) => { commit = resolve; }));
  const h = setup();
  await h.start();
  fireEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(h.node.port.postMessage).toHaveBeenCalledWith("pause");
  expect(h.props.onStateChange).toHaveBeenLastCalledWith("paused");
  fireEvent.click(screen.getByRole("button", { name: "Resume" }));
  expect(h.node.port.postMessage).toHaveBeenCalledWith("resume");
  expect(h.props.onStateChange).toHaveBeenLastCalledWith("recording");
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  await waitFor(() => expect(storage.appendRecordingChunk).toHaveBeenCalledOnce());
  fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" }));
  expect(h.node.port.postMessage).toHaveBeenCalledWith("stop");
  h.send({ type: "chunk", bytes: new Uint8Array([2, 0]).buffer });
  h.send({ type: "stopped" });
  expect(h.props.onRecorded).not.toHaveBeenCalled();
  await act(async () => { commit(); });
  await waitFor(() => expect(h.props.onRecorded).toHaveBeenCalledOnce());
  expect(storage.appendRecordingChunk).toHaveBeenNthCalledWith(2, "draft-1", expect.any(String), 1, expect.any(Blob));
  const [audio, id, saved] = h.props.onRecorded.mock.calls[0];
  expect(id).toEqual(expect.any(String));
  expect(saved).toBe(true);
  expect((audio as Blob).size).toBe(48);
  expect(Array.from((await blobBytes(audio as Blob)).slice(44))).toEqual([1, 0, 2, 0]);
  expect(h.stopTrack).toHaveBeenCalledOnce();
  expect(h.close).toHaveBeenCalledOnce();
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("processor errors preserve committed segments and notify the parent", async () => {
  const h = setup();
  await h.start();
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  await screen.findByText("Audio checkpoint saved on this device.");
  act(() => h.node.onprocessorerror?.());
  expect(h.node.port.postMessage).toHaveBeenCalledWith("stop");
  expect(h.props.onPersistenceError).toHaveBeenCalledOnce();
  expect(screen.getByRole("alert").textContent).toMatch(/Saved checkpoints may still be recoverable/);
  h.send({ type: "stopped" });
  await waitFor(() => expect(h.props.onRecorded).toHaveBeenCalledOnce());
  expect(h.props.onRecorded.mock.calls[0][2]).toBe(false);
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("an unexpectedly ended microphone stops capture and preserves checkpoints", async () => {
  const h = setup();
  await h.start();
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  await screen.findByText("Audio checkpoint saved on this device.");
  act(() => {
    h.track.dispatchEvent(new Event("ended"));
    h.track.dispatchEvent(new Event("ended"));
  });
  expect(h.props.onPersistenceError).toHaveBeenCalledOnce();
  expect(screen.getByRole("alert").textContent).toMatch(/microphone stopped.*checkpoints may still be recoverable/i);
  expect(h.node.port.postMessage).toHaveBeenCalledTimes(1);
  expect(h.node.port.postMessage).toHaveBeenCalledWith("stop");
  h.send({ type: "stopped" });
  await waitFor(() => expect(h.props.onRecorded).toHaveBeenCalledOnce());
  const [audio, , saved] = h.props.onRecorded.mock.calls[0];
  expect(saved).toBe(false);
  expect(Array.from((await blobBytes(audio as Blob)).slice(44))).toEqual([1, 0]);
  expect(storage.appendRecordingChunk).toHaveBeenCalledOnce();
  expect(storage.deleteDraft).not.toHaveBeenCalled();
});

test("a track ended event after an intentional stop does not report failure", async () => {
  const h = setup();
  await h.start();
  h.send({ type: "chunk", bytes: new Uint8Array([1, 0]).buffer });
  await screen.findByText("Audio checkpoint saved on this device.");
  fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" }));
  act(() => { h.track.dispatchEvent(new Event("ended")); });
  expect(h.props.onPersistenceError).not.toHaveBeenCalled();
  h.send({ type: "stopped" });
  await waitFor(() => expect(h.props.onRecorded).toHaveBeenCalledOnce());
  expect(h.props.onRecorded.mock.calls[0][2]).toBe(true);
});

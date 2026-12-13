import { afterEach, describe, expect, it, vi } from "vitest";
import {
  appendRecordingChunk,
  createRecording,
  deleteDraft,
  listDrafts,
  listRecordings,
  loadRecording,
  pcmWav,
  saveDraft,
  type MeetingDraft,
} from "./meeting-drafts";

const draft: MeetingDraft = {
  id: "draft-1", updatedAt: 1, customer: "Example", project: "Example",
  market: "ES-IT", startDate: "2026-01-01", lang: "en", step: 0,
  asked: [], source: "record", transcript: "", transcribedRecordings: [],
};

// These event-driven mocks exercise our integration contract, not IndexedDB itself.
function harness() {
  const requests: Record<string, { result?: unknown; onsuccess?: () => void }> = {};
  const request = (name: string) => {
    const value = {};
    requests[name] = value;
    return value;
  };
  const indexes = {
    recordings: { openCursor: vi.fn(() => request("recordingCursor")), getAll: vi.fn(() => request("recordings")) },
    chunks: { openCursor: vi.fn(() => request("chunkCursor")) },
  };
  const stores = {
    drafts: {
      getAll: vi.fn(() => request("drafts")),
      get: vi.fn(() => request("draft")),
      put: vi.fn(),
      delete: vi.fn(),
    },
    recordings: {
      get: vi.fn(() => request("recording")),
      add: vi.fn(),
      index: vi.fn(() => indexes.recordings),
    },
    chunks: {
      getAll: vi.fn(() => request("chunks")),
      add: vi.fn(),
      index: vi.fn(() => indexes.chunks),
    },
  };
  const tx = {
    error: null as Error | null,
    oncomplete: undefined as (() => void) | undefined,
    onabort: undefined as (() => void) | undefined,
    onerror: undefined as (() => void) | undefined,
    objectStore: vi.fn((name: keyof typeof stores) => stores[name]),
    abort: vi.fn(() => queueMicrotask(() => tx.onabort?.())),
  };
  const db = {
    transaction: vi.fn(() => tx),
    close: vi.fn(),
    onversionchange: undefined as (() => void) | undefined,
  };
  const openRequest = {
    result: db,
    onsuccess: undefined as (() => void) | undefined,
    onerror: undefined as (() => void) | undefined,
    onblocked: undefined as (() => void) | undefined,
  };
  const open = vi.fn(() => {
    queueMicrotask(() => openRequest.onsuccess?.());
    return openRequest;
  });
  vi.stubGlobal("indexedDB", { open });
  const only = vi.fn((key: unknown) => ({ only: key }));
  const bound = vi.fn((lower: unknown, upper: unknown) => ({ lower, upper }));
  vi.stubGlobal("IDBKeyRange", { only, bound });
  return { requests, stores, indexes, tx, db, open, only, bound };
}

async function started() {
  await Promise.resolve();
  await Promise.resolve();
}

function bytes(blob: Blob): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(blob);
  });
}

afterEach(() => vi.unstubAllGlobals());

describe("meeting draft storage", () => {
  it("reports unavailable IndexedDB and invalid chunk indexes", async () => {
    vi.stubGlobal("indexedDB", undefined);
    await expect(listDrafts()).rejects.toThrow("IndexedDB is unavailable");
    await expect(appendRecordingChunk("d", "r", -1, new Blob())).rejects.toThrow("index");
    await expect(appendRecordingChunk("d", "r", 1.5, new Blob())).rejects.toThrow("index");
  });

  it("waits for the write transaction to commit and closes its connection", async () => {
    const h = harness();
    let settled = false;
    const result = saveDraft(draft).then(() => { settled = true; });
    await started();
    expect(h.stores.drafts.put).toHaveBeenCalledWith(draft);
    expect(settled).toBe(false);
    expect(h.db.close).not.toHaveBeenCalled();
    h.tx.oncomplete?.();
    await result;
    expect(h.db.close).toHaveBeenCalledOnce();
  });

  it("propagates transaction aborts rather than treating a request as a commit", async () => {
    const h = harness();
    const result = saveDraft(draft);
    await started();
    h.tx.error = new Error("Quota exceeded");
    h.tx.onabort?.();
    await expect(result).rejects.toThrow("Quota exceeded");
    expect(h.db.close).toHaveBeenCalledOnce();
  });

  it("reports blocked upgrades and closes a late connection", async () => {
    const close = vi.fn();
    const request = {
      result: { close },
      onblocked: undefined as (() => void) | undefined,
      onsuccess: undefined as (() => void) | undefined,
    };
    vi.stubGlobal("indexedDB", { open: vi.fn(() => request) });
    const result = listDrafts();
    request.onblocked?.();
    await expect(result).rejects.toThrow("blocked");
    request.onsuccess?.();
    expect(close).toHaveBeenCalledOnce();
  });

  it("reads drafts and draft-scoped recording metadata", async () => {
    const h = harness();
    const drafts = listDrafts();
    await started();
    h.requests.drafts.result = [draft];
    h.requests.drafts.onsuccess?.();
    h.tx.oncomplete?.();
    await expect(drafts).resolves.toEqual([draft]);

    const recordings = listRecordings("draft-1");
    await started();
    expect(h.only).toHaveBeenCalledWith("draft-1");
    const metadata = { id: "r", draftId: "draft-1", mimeType: "audio/webm", createdAt: 1 };
    h.requests.recordings.result = [metadata];
    h.requests.recordings.onsuccess?.();
    h.tx.oncomplete?.();
    await expect(recordings).resolves.toEqual([metadata]);
  });

  it("requires a parent draft or recording and refuses to overwrite a chunk", async () => {
    const h = harness();
    const recording = { id: "r", draftId: "draft-1", mimeType: "audio/webm", createdAt: 1 };
    const create = createRecording(recording);
    await started();
    h.requests.draft.result = draft;
    h.requests.draft.onsuccess?.();
    expect(h.stores.recordings.add).toHaveBeenCalledWith(recording);
    h.tx.oncomplete?.();
    await create;

    const chunk = new Blob(["audio"]);
    const append = appendRecordingChunk("draft-1", "r", 3, chunk);
    await started();
    h.requests.recording.result = recording;
    h.requests.recording.onsuccess?.();
    expect(h.stores.chunks.add).toHaveBeenCalledWith({ draftId: "draft-1", recordingId: "r", index: 3, chunk });
    h.tx.oncomplete?.();
    await append;

    const missing = appendRecordingChunk("draft-1", "missing", 0, chunk);
    await started();
    h.requests.recording.onsuccess?.();
    await expect(missing).rejects.toThrow("missing recording");
    expect(h.tx.abort).toHaveBeenCalled();
  });

  it("loads the chunk key range in index order and preserves the recording MIME type", async () => {
    const h = harness();
    const result = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.result = { id: "r", draftId: "draft-1", mimeType: "audio/webm", createdAt: 1 };
    h.requests.recording.onsuccess?.();
    expect(h.bound).toHaveBeenCalledWith(["draft-1", "r", 0], ["draft-1", "r", Number.MAX_SAFE_INTEGER]);
    h.requests.chunks.result = [{ index: 0, chunk: new Blob(["one"]) }, { index: 1, chunk: new Blob(["two"]) }];
    h.requests.chunks.onsuccess?.();
    h.tx.oncomplete?.();
    const blob = await result;
    expect(blob.size).toBe(6);
    expect(blob.type).toBe("audio/webm");
    expect(Array.from(await bytes(blob))).toEqual([111, 110, 101, 116, 119, 111]);
  });

  it("wraps ordered PCM chunks as a valid mono 16-bit WAV", async () => {
    const h = harness();
    const result = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.result = { mimeType: "audio/x-pcm;rate=48000" };
    h.requests.recording.onsuccess?.();
    h.requests.chunks.result = [
      { index: 0, chunk: new Blob([new Uint8Array([0x34, 0x12])]) },
      { index: 1, chunk: new Blob([new Uint8Array([0xfe, 0xff])]) },
    ];
    h.requests.chunks.onsuccess?.();
    h.tx.oncomplete?.();
    const blob = await result;
    expect(blob.type).toBe("audio/wav");
    expect(blob.size).toBe(48);
    const data = await bytes(blob);
    const header = new DataView(data.buffer);
    const text = (start: number, end: number) => String.fromCharCode(...data.slice(start, end));
    expect(text(0, 4)).toBe("RIFF");
    expect(header.getUint32(4, true)).toBe(40);
    expect(text(8, 16)).toBe("WAVEfmt ");
    expect(header.getUint32(16, true)).toBe(16);
    expect(header.getUint16(20, true)).toBe(1);
    expect(header.getUint16(22, true)).toBe(1);
    expect(header.getUint32(24, true)).toBe(48000);
    expect(header.getUint32(28, true)).toBe(96000);
    expect(header.getUint16(32, true)).toBe(2);
    expect(header.getUint16(34, true)).toBe(16);
    expect(text(36, 40)).toBe("data");
    expect(header.getUint32(40, true)).toBe(4);
    expect(Array.from(data.slice(44))).toEqual([0x34, 0x12, 0xfe, 0xff]);
  });

  it("exports the same WAV wrapper for in-memory fallback, including split samples", async () => {
    const blob = pcmWav([new Blob([new Uint8Array([0x34])]), new Blob([new Uint8Array([0x12])])], 16000);
    const data = await bytes(blob);
    expect(blob.type).toBe("audio/wav");
    expect(new DataView(data.buffer).getUint32(24, true)).toBe(16000);
    expect(Array.from(data.slice(44))).toEqual([0x34, 0x12]);
  });

  it.each([0, -1, 1.5, NaN, Infinity, 2147483648])("rejects invalid PCM sample rate %s", (rate) => {
    expect(() => pcmWav([new Blob(["ab"])], rate)).toThrow("sample rate");
  });

  it("rejects empty, unaligned, and oversized PCM without allocating the audio", () => {
    expect(() => pcmWav([], 48000)).toThrow("no audio data");
    expect(() => pcmWav([new Blob(["abc"])], 48000)).toThrow("aligned");
    expect(() => pcmWav([{ size: 0xffffffff - 36 + 1 } as Blob], 48000)).toThrow("RIFF size limit");
    expect(() => pcmWav([{ size: 0xffffffff - 37 } as Blob, { size: 2 } as Blob], 48000)).toThrow("RIFF size limit");
  });

  it.each(["audio/x-pcm", "audio/x-pcm;rate=0", "audio/x-pcm;rate=1.5", "audio/x-pcm;rate=2147483648"])(
    "rejects malformed or invalid PCM MIME type %s", async (mimeType) => {
      const h = harness();
      const result = loadRecording("draft-1", "r");
      await started();
      h.requests.recording.result = { mimeType };
      h.requests.recording.onsuccess?.();
      h.requests.chunks.result = [{ index: 0, chunk: new Blob(["ab"]) }];
      h.requests.chunks.onsuccess?.();
      await expect(result).rejects.toThrow(/PCM/);
      expect(h.tx.abort).toHaveBeenCalledOnce();
    },
  );

  it("rejects an incomplete PCM sample during reconstruction", async () => {
    const h = harness();
    const result = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.result = { mimeType: "audio/x-pcm;rate=48000" };
    h.requests.recording.onsuccess?.();
    h.requests.chunks.result = [{ index: 0, chunk: new Blob(["a"]) }];
    h.requests.chunks.onsuccess?.();
    await expect(result).rejects.toThrow("aligned");
  });

  it.each([[1, 2], [0, 2]])("rejects noncontiguous chunk indexes %s and %s", async (first, second) => {
    const h = harness();
    const result = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.result = { mimeType: "audio/webm" };
    h.requests.recording.onsuccess?.();
    h.requests.chunks.result = [
      { index: first, chunk: new Blob(["one"]) },
      { index: second, chunk: new Blob(["two"]) },
    ];
    h.requests.chunks.onsuccess?.();
    await expect(result).rejects.toThrow("Recording chunks are not contiguous");
    expect(h.tx.abort).toHaveBeenCalledOnce();
  });

  it("rejects missing and empty recordings", async () => {
    const h = harness();
    const missing = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.onsuccess?.();
    await expect(missing).rejects.toThrow("Recording not found");

    const empty = loadRecording("draft-1", "r");
    await started();
    h.requests.recording.result = { mimeType: "audio/webm" };
    h.requests.recording.onsuccess?.();
    h.requests.chunks.result = [];
    h.requests.chunks.onsuccess?.();
    await expect(empty).rejects.toThrow("no audio data");
  });

  it("deletes draft, recordings and chunks in one transaction", async () => {
    const h = harness();
    const result = deleteDraft("draft-1");
    await started();
    expect(h.db.transaction).toHaveBeenCalledWith(["drafts", "recordings", "chunks"], "readwrite");
    expect(h.stores.drafts.delete).toHaveBeenCalledWith("draft-1");
    expect(h.only).toHaveBeenCalledWith("draft-1");
    const cursor = { delete: vi.fn(), continue: vi.fn() };
    h.requests.recordingCursor.result = cursor;
    h.requests.recordingCursor.onsuccess?.();
    h.requests.chunkCursor.result = cursor;
    h.requests.chunkCursor.onsuccess?.();
    expect(cursor.delete).toHaveBeenCalledTimes(2);
    expect(cursor.continue).toHaveBeenCalledTimes(2);
    h.tx.oncomplete?.();
    await result;
  });

  it("propagates an aborted deletion instead of reporting success", async () => {
    const h = harness();
    const result = deleteDraft("draft-1");
    await started();
    h.tx.error = new Error("Deletion failed");
    h.tx.onabort?.();
    await expect(result).rejects.toThrow("Deletion failed");
    expect(h.db.close).toHaveBeenCalledOnce();
  });
});

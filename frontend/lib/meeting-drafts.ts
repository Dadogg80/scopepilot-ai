export interface MeetingDraft {
  id: string;
  updatedAt: number;
  customer: string;
  project: string;
  market: "ES-IT" | "NO-UK";
  startDate: string;
  lang: "en" | "no";
  step: number;
  asked: string[];
  source: "record" | "upload" | "paste";
  transcript: string;
  transcribedRecordings: string[];
}

export interface MeetingRecording {
  id: string;
  draftId: string;
  mimeType: string;
  createdAt: number;
}

interface RecordingChunk {
  draftId: string;
  recordingId: string;
  index: number;
  chunk: Blob;
}

const DATABASE = "scopepilot-meeting-drafts";
const VERSION = 1;
const DRAFTS = "drafts";
const RECORDINGS = "recordings";
const CHUNKS = "chunks";
const BY_DRAFT = "byDraft";

/** Wrap mono signed 16-bit little-endian PCM bytes in a standard RIFF/WAVE container. */
export function pcmWav(chunks: Blob[], sampleRate: number): Blob {
  // Both the sample rate and the mono, 16-bit byte rate must fit in uint32.
  if (!Number.isSafeInteger(sampleRate) || sampleRate < 1 || sampleRate > Math.floor(0xffffffff / 2)) {
    throw new Error("Invalid PCM sample rate");
  }
  let length = 0;
  for (const chunk of chunks) {
    if (!Number.isSafeInteger(chunk.size) || chunk.size < 0 || chunk.size > 0xffffffff - 36 - length) {
      throw new Error("PCM data exceeds the RIFF size limit");
    }
    length += chunk.size;
  }
  if (!length) throw new Error("Recording has no audio data");
  if (length % 2 !== 0) throw new Error("PCM data is not aligned to 16-bit samples");

  const header = new ArrayBuffer(44);
  const view = new DataView(header);
  const writeText = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  writeText(0, "RIFF");
  view.setUint32(4, 36 + length, true);
  writeText(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeText(36, "data");
  view.setUint32(40, length, true);
  return new Blob([header, ...chunks], { type: "audio/wav" });
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("IndexedDB is unavailable"));
      return;
    }

    let request: IDBOpenDBRequest;
    try {
      request = indexedDB.open(DATABASE, VERSION);
    } catch (error) {
      reject(error);
      return;
    }

    let blocked = false;
    request.onupgradeneeded = () => {
      const db = request.result;
      db.createObjectStore(DRAFTS, { keyPath: "id" });
      db.createObjectStore(RECORDINGS, { keyPath: ["draftId", "id"] })
        .createIndex(BY_DRAFT, "draftId");
      db.createObjectStore(CHUNKS, { keyPath: ["draftId", "recordingId", "index"] })
        .createIndex(BY_DRAFT, "draftId");
    };
    request.onerror = () => reject(request.error ?? new Error("Unable to open IndexedDB"));
    request.onblocked = () => {
      blocked = true;
      reject(new Error("IndexedDB upgrade is blocked by another connection"));
    };
    request.onsuccess = () => {
      const db = request.result;
      if (blocked) {
        db.close();
        return;
      }
      db.onversionchange = () => db.close();
      resolve(db);
    };
  });
}

async function transact<T>(
  stores: string[],
  mode: IDBTransactionMode,
  run: (transaction: IDBTransaction, setResult: (value: T) => void, fail: (error: Error) => void) => void,
): Promise<T> {
  const db = await openDatabase();
  try {
    return await new Promise<T>((resolve, reject) => {
      let transaction: IDBTransaction;
      try {
        transaction = db.transaction(stores, mode);
      } catch (error) {
        reject(error);
        return;
      }
      let result: T;
      let failure: Error | undefined;
      transaction.oncomplete = () => resolve(result);
      transaction.onabort = () => reject(failure ?? transaction.error ?? new Error("IndexedDB transaction aborted"));
      // Request errors abort the transaction by default; wait for its abort event.
      transaction.onerror = () => {};
      const fail = (error: Error) => {
        failure = error;
        transaction.abort();
      };
      try {
        run(transaction, (value) => { result = value; }, fail);
      } catch (error) {
        failure = error instanceof Error ? error : new Error("IndexedDB operation failed");
        transaction.abort();
      }
    });
  } finally {
    db.close();
  }
}

export function listDrafts(): Promise<MeetingDraft[]> {
  return transact([DRAFTS], "readonly", (tx, setResult) => {
    const request = tx.objectStore(DRAFTS).getAll();
    request.onsuccess = () => setResult(request.result as MeetingDraft[]);
  });
}

export function saveDraft(draft: MeetingDraft): Promise<void> {
  return transact([DRAFTS], "readwrite", (tx) => {
    tx.objectStore(DRAFTS).put(draft);
  });
}

export function deleteDraft(id: string): Promise<void> {
  return transact([DRAFTS, RECORDINGS, CHUNKS], "readwrite", (tx) => {
    tx.objectStore(DRAFTS).delete(id);
    for (const name of [RECORDINGS, CHUNKS]) {
      const request = tx.objectStore(name).index(BY_DRAFT).openCursor(IDBKeyRange.only(id));
      request.onsuccess = () => {
        const cursor = request.result;
        if (cursor) {
          cursor.delete();
          cursor.continue();
        }
      };
    }
  });
}

export function createRecording(recording: MeetingRecording): Promise<void> {
  return transact([DRAFTS, RECORDINGS], "readwrite", (tx, _setResult, fail) => {
    const request = tx.objectStore(DRAFTS).get(recording.draftId);
    request.onsuccess = () => {
      if (!request.result) {
        fail(new Error("Cannot create a recording for a missing draft"));
        return;
      }
      tx.objectStore(RECORDINGS).add(recording);
    };
  });
}

export function appendRecordingChunk(
  draftId: string,
  recordingId: string,
  index: number,
  chunk: Blob,
): Promise<void> {
  if (!Number.isSafeInteger(index) || index < 0) {
    return Promise.reject(new Error("Recording chunk index must be a non-negative safe integer"));
  }
  return transact([RECORDINGS, CHUNKS], "readwrite", (tx, _setResult, fail) => {
    const request = tx.objectStore(RECORDINGS).get([draftId, recordingId]);
    request.onsuccess = () => {
      if (!request.result) {
        fail(new Error("Cannot append a chunk to a missing recording"));
        return;
      }
      const value: RecordingChunk = { draftId, recordingId, index, chunk };
      tx.objectStore(CHUNKS).add(value);
    };
  });
}

export function listRecordings(draftId: string): Promise<MeetingRecording[]> {
  return transact([RECORDINGS], "readonly", (tx, setResult) => {
    const request = tx.objectStore(RECORDINGS).index(BY_DRAFT).getAll(IDBKeyRange.only(draftId));
    request.onsuccess = () => setResult(request.result as MeetingRecording[]);
  });
}

export function loadRecording(draftId: string, recordingId: string): Promise<Blob> {
  return transact([RECORDINGS, CHUNKS], "readonly", (tx, setResult, fail) => {
    const recordingRequest = tx.objectStore(RECORDINGS).get([draftId, recordingId]);
    recordingRequest.onsuccess = () => {
      const recording = recordingRequest.result as MeetingRecording | undefined;
      if (!recording) {
        fail(new Error("Recording not found"));
        return;
      }
      const range = IDBKeyRange.bound(
        [draftId, recordingId, 0],
        [draftId, recordingId, Number.MAX_SAFE_INTEGER],
      );
      const chunksRequest = tx.objectStore(CHUNKS).getAll(range);
      chunksRequest.onsuccess = () => {
        const chunks = chunksRequest.result as RecordingChunk[];
        if (chunks.some((entry, index) => entry.index !== index)) {
          fail(new Error("Recording chunks are not contiguous"));
          return;
        }
        try {
          const parts = chunks.map((entry) => entry.chunk);
          const mimeType = recording.mimeType.trim();
          let blob: Blob;
          if (/^audio\/x-pcm(?:\s*;|\s*$)/i.test(mimeType)) {
            const match = /^audio\/x-pcm\s*;\s*rate\s*=\s*(\d+)\s*$/i.exec(mimeType);
            if (!match) throw new Error("Invalid PCM recording MIME type or sample rate");
            blob = pcmWav(parts, Number(match[1]));
          } else {
            blob = new Blob(parts, { type: recording.mimeType });
            if (!blob.size) throw new Error("Recording has no audio data");
          }
          setResult(blob);
        } catch (error) {
          fail(error instanceof Error ? error : new Error("Unable to reconstruct recording"));
        }
      };
    };
  });
}

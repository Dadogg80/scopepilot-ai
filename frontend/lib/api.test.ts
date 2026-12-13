import { webcrypto } from "node:crypto";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { retryRun } from "./api";
import { retryIdempotencyKey } from "./retry-key-store";

const id = "run-to-retry";
const sourceTranscript = "Source transcript";
const keyPattern = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;

type KeyRecord = { fingerprint: string; key: string };
type FakeRequest = {
  result?: unknown;
  error?: Error | null;
  onsuccess?: (() => void) | null;
  onerror?: (() => void) | null;
};

/** Minimal event-driven IndexedDB fake that serializes readwrite transactions. */
function indexedDbHarness() {
  const records = new Map<string, KeyRecord>();
  const transactionModes: IDBTransactionMode[] = [];
  let storeCreated = false;
  let transactionTail = Promise.resolve();

  const database = {
    objectStoreNames: { contains: vi.fn((name: string) => storeCreated && name === "keys") },
    createObjectStore: vi.fn(() => {
      storeCreated = true;
      return {};
    }),
    close: vi.fn(),
    onversionchange: null as (() => void) | null,
    transaction: vi.fn((_names: string[], mode: IDBTransactionMode) => {
      transactionModes.push(mode);
      const operations: (() => void)[] = [];
      let active = true;
      let release!: () => void;
      const completion = new Promise<void>((resolve) => { release = resolve; });
      const previous = transactionTail;
      transactionTail = completion;

      const transaction = {
        error: null as Error | null,
        oncomplete: null as (() => void) | null,
        onabort: null as (() => void) | null,
        onerror: null as (() => void) | null,
        objectStore: vi.fn(() => ({
          get: vi.fn((fingerprint: string) => {
            const request: FakeRequest = {};
            operations.push(() => {
              request.result = records.get(fingerprint);
              request.onsuccess?.();
              processNext();
            });
            return request as unknown as IDBRequest;
          }),
          add: vi.fn((record: KeyRecord) => {
            const request: FakeRequest = {};
            operations.push(() => {
              if (records.has(record.fingerprint)) {
                request.error = new Error("Duplicate key");
                request.onerror?.();
                transaction.abort();
                return;
              }
              records.set(record.fingerprint, record);
              request.onsuccess?.();
              processNext();
            });
            return request as unknown as IDBRequest;
          }),
        })),
        abort: vi.fn(() => {
          if (!active) return;
          active = false;
          transaction.onabort?.();
          release();
        }),
      };

      function processNext() {
        if (!active) return;
        const operation = operations.shift();
        if (operation) {
          operation();
          return;
        }
        active = false;
        transaction.oncomplete?.();
        release();
      }

      previous.then(() => queueMicrotask(processNext));
      return transaction as unknown as IDBTransaction;
    }),
  };
  const open = vi.fn(() => {
    const request: {
      result: unknown;
      error: Error | null;
      onupgradeneeded?: (() => void) | null;
      onsuccess?: (() => void) | null;
      onerror?: (() => void) | null;
      onblocked?: (() => void) | null;
    } = { result: database, error: null };
    queueMicrotask(() => {
      if (!storeCreated) request.onupgradeneeded?.();
      request.onsuccess?.();
    });
    return request as unknown as IDBOpenDBRequest;
  });
  vi.stubGlobal("indexedDB", { open });
  return { records, transactionModes, database, open };
}

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("crypto", webcrypto);
});
afterEach(() => {
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("overlapping and replayed equivalent retries reuse the persisted IndexedDB key", async () => {
  const db = indexedDbHarness();
  localStorage.setItem("scopepilot-theme", "dark");
  let respond!: (response: Response) => void;
  const request = vi.fn<typeof fetch>(() => new Promise<Response>((resolve) => { respond = resolve; }));
  vi.stubGlobal("fetch", request);

  const first = retryRun(id, undefined, sourceTranscript);
  const overlapping = retryRun(id, undefined, sourceTranscript);
  await vi.waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  const [url, init] = request.mock.calls[0];
  const firstHeaders = new Headers(init?.headers);
  expect(url).toBe(`/api/runs/${id}/retry`);
  expect(init?.method).toBe("POST");
  expect(init?.body).toBeUndefined();
  expect(firstHeaders.get("idempotency-key")).toMatch(keyPattern);

  const original = {
    run_id: "new-run",
    lineage_id: "lineage",
    parent_run_id: id,
    supersedes_run_id: null,
  };
  respond(Response.json(original, { status: 202 }));
  await expect(Promise.all([first, overlapping])).resolves.toEqual([original, original]);

  // An explicit transcript is Python-stripped by the backend; the same effective payload
  // must use the same key as the omitted-body retry.
  const replay = retryRun(id, ` \u001c${sourceTranscript}\u0085\t`, sourceTranscript);
  await vi.waitFor(() => expect(request).toHaveBeenCalledTimes(2));
  const [, replayInit] = request.mock.calls[1];
  const replayHeaders = new Headers(replayInit?.headers);
  expect(replayHeaders.get("idempotency-key")).toBe(firstHeaders.get("idempotency-key"));
  expect(JSON.parse(String(replayInit?.body))).toEqual({ transcript: sourceTranscript });
  respond(Response.json(original, { status: 202 }));
  await expect(replay).resolves.toEqual(original);

  expect(db.open).toHaveBeenCalledWith("scopepilot-retry-idempotency", 1);
  expect(db.database.createObjectStore).toHaveBeenCalledWith("keys", { keyPath: "fingerprint" });
  expect(db.transactionModes.every((mode) => mode === "readwrite")).toBe(true);
  expect(db.records.size).toBe(1);
  expect([...db.records.values()][0]).toEqual({
    fingerprint: [...db.records.keys()][0],
    key: firstHeaders.get("idempotency-key"),
  });
  expect(localStorage.length).toBe(1);
  expect(localStorage.getItem("scopepilot-theme")).toBe("dark");
});

test("concurrent IndexedDB transactions allocate one key across independent callers", async () => {
  const db = indexedDbHarness();

  const [first, second] = await Promise.all([
    retryIdempotencyKey(id, sourceTranscript),
    retryIdempotencyKey(id, sourceTranscript),
  ]);

  expect(first).toMatch(keyPattern);
  expect(second).toBe(first);
  expect(db.records.size).toBe(1);
  expect(db.transactionModes).toEqual(["readwrite", "readwrite"]);
  const stored = [...db.records.values()][0];
  expect(Object.keys(stored).sort()).toEqual(["fingerprint", "key"]);
  expect(JSON.stringify(stored)).not.toContain(id);
  expect(JSON.stringify(stored)).not.toContain(sourceTranscript);
});

test("a lost response retains the key across retry and changed payloads use another key", async () => {
  indexedDbHarness();
  const request = vi.fn<typeof fetch>()
    .mockRejectedValueOnce(new Error("response lost after submission"))
    .mockResolvedValueOnce(Response.json({
      run_id: "original-child",
      lineage_id: "lineage",
      parent_run_id: id,
      supersedes_run_id: null,
    }, { status: 202 }))
    .mockResolvedValueOnce(Response.json({
      run_id: "different-child",
      lineage_id: "lineage",
      parent_run_id: id,
      supersedes_run_id: null,
    }, { status: 202 }));
  vi.stubGlobal("fetch", request);

  await expect(retryRun(id, "  corrected transcript  ", sourceTranscript))
    .rejects.toThrow("Cannot reach the local ScopePilot server.");
  const firstKey = new Headers(request.mock.calls[0][1]?.headers).get("idempotency-key");
  expect(firstKey).toMatch(keyPattern);

  await expect(retryRun(id, "\tcorrected transcript\u001c", sourceTranscript))
    .resolves.toMatchObject({ run_id: "original-child" });
  const replayKey = new Headers(request.mock.calls[1][1]?.headers).get("idempotency-key");
  expect(replayKey).toBe(firstKey);
  expect(JSON.parse(String(request.mock.calls[1][1]?.body))).toEqual({ transcript: "corrected transcript" });

  await expect(retryRun(id, "different transcript", sourceTranscript))
    .resolves.toMatchObject({ run_id: "different-child" });
  const changedPayloadKey = new Headers(request.mock.calls[2][1]?.headers).get("idempotency-key");
  expect(changedPayloadKey).toMatch(keyPattern);
  expect(changedPayloadKey).not.toBe(firstKey);
});

test("a retry is not sent when the source transcript or IndexedDB is unavailable", async () => {
  const request = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", request);

  await expect(retryRun(id)).rejects.toThrow("The source transcript is unavailable");
  expect(request).not.toHaveBeenCalled();

  vi.stubGlobal("indexedDB", undefined);
  await expect(retryRun(id, undefined, sourceTranscript))
    .rejects.toThrow("Persistent browser storage is unavailable");
  expect(request).not.toHaveBeenCalled();
});

test("the persisted idempotency key is scoped to the source run", async () => {
  indexedDbHarness();
  const request = vi.fn<typeof fetch>().mockResolvedValue(Response.json({
    run_id: "child",
    lineage_id: "lineage",
    parent_run_id: id,
    supersedes_run_id: null,
  }, { status: 202 }));
  vi.stubGlobal("fetch", request);

  await retryRun(id, "same transcript", sourceTranscript);
  await retryRun("another-source", "same transcript", sourceTranscript);

  const firstKey = new Headers(request.mock.calls[0][1]?.headers).get("idempotency-key");
  const secondKey = new Headers(request.mock.calls[1][1]?.headers).get("idempotency-key");
  expect(firstKey).toMatch(keyPattern);
  expect(secondKey).toMatch(keyPattern);
  expect(secondKey).not.toBe(firstKey);
});

test("clarification answers are sent separately and only their hash is persisted for retry idempotency", async () => {
  const db = indexedDbHarness();
  const request = vi.fn<typeof fetch>().mockResolvedValue(Response.json({
    run_id: "child",
    lineage_id: "lineage",
    parent_run_id: id,
    supersedes_run_id: null,
  }, { status: 202 }));
  vi.stubGlobal("fetch", request);

  const answer = { clarification_id: "CL-123", answer: "No external integrations" };
  await retryRun(id, undefined, sourceTranscript, [answer]);
  await retryRun(id, undefined, sourceTranscript, [{ ...answer, answer: "Changed answer" }]);

  const firstInit = request.mock.calls[0][1];
  const firstPayload = JSON.parse(String(firstInit?.body));
  expect(firstPayload).toEqual({ answers: [{ ...answer, complete: false }] });
  const firstKey = new Headers(firstInit?.headers).get("idempotency-key");
  const secondKey = new Headers(request.mock.calls[1][1]?.headers).get("idempotency-key");
  expect(secondKey).not.toBe(firstKey);

  const reopening = {
    clarification_id: "CL-RESOLVED",
    reason: "Customer changed the integration decision.",
    evidence: "Synthetic customer email",
  };
  await retryRun(id, undefined, sourceTranscript, [], [reopening]);
  expect(JSON.parse(String(request.mock.calls[2][1]?.body))).toEqual({ reopenings: [reopening] });
  expect(db.records.size).toBe(3);
  const persisted = JSON.stringify([...db.records.values()]);
  expect(persisted).not.toContain(answer.clarification_id);
  expect(persisted).not.toContain(answer.answer);
  expect(persisted).not.toContain(reopening.reason);
  expect(persisted).not.toContain(reopening.evidence);
});

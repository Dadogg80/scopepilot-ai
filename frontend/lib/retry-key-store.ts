const DATABASE = "scopepilot-retry-idempotency";
const VERSION = 1;
const KEYS = "keys";
const LOWERCASE_UUID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
const STORAGE_ERROR = "Persistent browser storage is unavailable; the retry was not sent.";

type RetryKeyRecord = { fingerprint: string; key: string };
export type RetryAnswer = { clarification_id: string; answer: string; complete?: boolean };
export type RetryReopening = {
  clarification_id: string;
  reason: string;
  evidence?: string;
  blocking?: boolean | null;
};
export type RetryDeferral = { clarification_id: string; reason: string };

function fingerprint(
  runId: string,
  effectiveTranscript: string,
  answers: RetryAnswer[],
  reopenings: RetryReopening[],
  deferrals: RetryDeferral[],
): Promise<string> {
  const cryptoApi = globalThis.crypto;
  if (!cryptoApi?.subtle) return Promise.reject(new Error("Secure fingerprinting is unavailable."));
  const input = answers.length || reopenings.length || deferrals.length
    ? JSON.stringify([
      "retry",
      runId,
      effectiveTranscript,
      [...answers].sort((left, right) => left.clarification_id.localeCompare(right.clarification_id)),
      [...reopenings].sort((left, right) => left.clarification_id.localeCompare(right.clarification_id)),
      [...deferrals].sort((left, right) => left.clarification_id.localeCompare(right.clarification_id)),
    ])
    : JSON.stringify(["retry", runId, effectiveTranscript]);
  return cryptoApi.subtle.digest("SHA-256", new TextEncoder().encode(input)).then((digest) =>
    [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
  );
}

function newIdempotencyKey(): string {
  const cryptoApi = globalThis.crypto;
  if (!cryptoApi) throw new Error("Secure UUID generation is unavailable.");
  if (typeof cryptoApi.randomUUID === "function") return cryptoApi.randomUUID();

  const bytes = cryptoApi.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error(STORAGE_ERROR));
      return;
    }

    let request: IDBOpenDBRequest;
    try {
      request = indexedDB.open(DATABASE, VERSION);
    } catch {
      reject(new Error(STORAGE_ERROR));
      return;
    }

    let blocked = false;
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(KEYS)) db.createObjectStore(KEYS, { keyPath: "fingerprint" });
    };
    request.onerror = () => reject(new Error(STORAGE_ERROR));
    request.onblocked = () => {
      blocked = true;
      reject(new Error(STORAGE_ERROR));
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

/**
 * Atomically allocate or retrieve a retry UUID. The isolated store contains only a
 * SHA-256 lookup fingerprint and UUID; raw transcript/customer data is never persisted.
 */
export async function retryIdempotencyKey(
  runId: string,
  effectiveTranscript: string,
  answers: RetryAnswer[] = [],
  reopenings: RetryReopening[] = [],
  deferrals: RetryDeferral[] = [],
): Promise<string> {
  const value = await fingerprint(runId, effectiveTranscript, answers, reopenings, deferrals);
  let db: IDBDatabase;
  try {
    db = await openDatabase();
  } catch {
    throw new Error(STORAGE_ERROR);
  }

  try {
    return await new Promise<string>((resolve, reject) => {
      let transaction: IDBTransaction;
      try {
        transaction = db.transaction([KEYS], "readwrite");
      } catch {
        reject(new Error(STORAGE_ERROR));
        return;
      }

      let result: string | undefined;
      let failure: Error | undefined;
      transaction.oncomplete = () => {
        if (result) resolve(result);
        else reject(new Error(STORAGE_ERROR));
      };
      transaction.onabort = () => reject(failure ?? new Error(STORAGE_ERROR));
      transaction.onerror = () => {};

      const fail = (error: Error) => {
        failure = error;
        try {
          transaction.abort();
        } catch {
          reject(error);
        }
      };

      try {
        const store = transaction.objectStore(KEYS);
        const get = store.get(value);
        get.onerror = () => fail(new Error(STORAGE_ERROR));
        get.onsuccess = () => {
          const record = get.result as RetryKeyRecord | undefined;
          if (record) {
            if (record.fingerprint !== value || !LOWERCASE_UUID.test(record.key)) {
              fail(new Error(STORAGE_ERROR));
              return;
            }
            result = record.key;
            return;
          }

          let key: string;
          try {
            key = newIdempotencyKey();
          } catch {
            fail(new Error(STORAGE_ERROR));
            return;
          }
          const add = store.add({ fingerprint: value, key } satisfies RetryKeyRecord);
          add.onerror = () => fail(new Error(STORAGE_ERROR));
          result = key;
        };
      } catch {
        fail(new Error(STORAGE_ERROR));
      }
    });
  } catch {
    throw new Error(STORAGE_ERROR);
  } finally {
    db.close();
  }
}

import { retryIdempotencyKey } from "@/lib/retry-key-store";

export type Step = {
  name: string;
  status: "running" | "done" | "failed";
  started_at?: string;
  ended_at?: string | null;
  input_tokens?: number;
  output_tokens?: number;
};

export type Finding = { id: string; severity: string; description: string; recommended_measure?: string };
type Item = { id: string; text: string };

export type TranscriptOccurrence = {
  /** 0-based, half-open offsets measured in JavaScript UTF-16 code units. */
  start_utf16: number;
  end_utf16: number;
  /** Exact excerpt from the run's stored transcript. */
  text: string;
};

export type BlockingIssue = {
  code: string;
  source: string;
  message: string;
  occurrences: TranscriptOccurrence[];
};

export type Pricing = {
  total_price: string; total_cost: string; contribution: string; floor_price: string; ip_fee: string;
  currency: string; margin_percent: string; status: string;
};

export type Result = {
  blocking_reasons?: string[];
  /** Optional structured contract; legacy runs may only include blocking_reasons. */
  blocking_issues?: BlockingIssue[];
  meeting_intelligence?: { requirements: Item[]; exclusions: Item[]; open_questions: Item[] };
  scope_requirements?: {
    project_overview: string;
    functional_requirements: Item[];
    out_of_scope: Item[];
    assumptions: Item[];
    open_questions?: Item[];
  };
  solution_architecture?: {
    architecture_summary: string;
    requirement_mapping: { requirement_id: string; decision: string; component_id: string | null; rationale: string }[];
  };
  estimation?: {
    tasks: { id: string; name: string; type: string; role: string; hours: number }[];
    totals: { new_build_hours: number; reuse_hours: number };
  };
  resource_plan?: {
    status: string;
    timeline: { start_date: string | null; end_date: string | null };
    assignments?: { task_id: string; role: string; hours: number; start_date: string; end_date: string }[];
  };
  resource_plan_problems?: string[];
  financial?: { pricing: Pricing; assessment?: { summary?: string } };
  risk_quality?: { status: string; findings: Finding[] };
  proposal?: { status: string; document?: string; problems?: string[] };
};

export type Run = {
  id: string;
  status: string;
  customer_name?: string;
  project_name?: string;
  transcript?: string;
  steps: Step[];
  error: string | null;
  approval_status: string | null;
  result: Result | null;
  lineage_id?: string | null;
  parent_run_id?: string | null;
  supersedes_run_id?: string | null;
  proposal_version?: string | null;
  lineage_history?: LineageEntry[];
};

export type LineageEntry = {
  id: string;
  lineage_sequence: number;
  created_at: string;
  status: string;
  approval_status: string | null;
  proposal_version: string | null;
  parent_run_id: string | null;
  supersedes_run_id: string | null;
};

export type RunSummary = {
  id: string; created_at: string; status: string; customer_name: string; project_name: string;
  total_price: string | null; currency: string | null; margin_percent?: string | null; margin_status?: string | null;
  open_questions?: number;
  lineage_id?: string | null;
  parent_run_id?: string | null;
  supersedes_run_id?: string | null;
  proposal_version?: string | null;
  approval_status?: string | null;
};

export type Proposal = {
  status: string;
  approved: boolean;
  version: string;
  valid_until: string;
  required_acknowledgements: string[];
  document: string;
  lineage_id?: string | null;
  parent_run_id?: string | null;
  supersedes_run_id?: string | null;
};

export type RetryResult = {
  run_id: string;
  lineage_id: string;
  parent_run_id: string;
  supersedes_run_id: string | null;
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    const headers = new Headers(init?.headers);
    headers.set("X-ScopePilot-Client", "web");
    response = await fetch(`/api${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new Error("Cannot reach the local ScopePilot server.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (HTTP ${response.status})`);
  }
  return body as T;
}

export const json = (data: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

const retriesInFlight = new Map<string, Promise<RetryResult>>();
const PYTHON_WHITESPACE = /[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/;

/** Match Python str.strip() so the client fingerprints the transcript the API will use. */
function stripPythonWhitespace(value: string): string {
  let start = 0;
  let end = value.length;
  while (start < end && PYTHON_WHITESPACE.test(value[start])) start += 1;
  while (end > start && PYTHON_WHITESPACE.test(value[end - 1])) end -= 1;
  return value.slice(start, end);
}

/**
 * Keep the same key across reloads for the same source/effective transcript.
 * The server replays a completed submission when the response to the first attempt was lost.
 */
export async function retryRun(
  runId: string,
  transcript?: string,
  sourceTranscript?: string,
): Promise<RetryResult> {
  const effectiveTranscript = transcript === undefined
    ? sourceTranscript
    : stripPythonWhitespace(transcript);
  if (effectiveTranscript === undefined) {
    throw new Error("The source transcript is unavailable; the retry was not sent.");
  }

  const key = await retryIdempotencyKey(runId, effectiveTranscript);
  const fingerprint = JSON.stringify([runId, effectiveTranscript]);
  const pending = retriesInFlight.get(fingerprint);
  if (pending) return pending;

  const init: RequestInit = transcript === undefined
    ? { method: "POST" }
    : json({ transcript: effectiveTranscript });
  const headers = new Headers(init.headers);
  headers.set("Idempotency-Key", key);
  init.headers = headers;

  const request = api<RetryResult>(
    `/runs/${encodeURIComponent(runId)}/retry`,
    init,
  ).finally(() => {
    if (retriesInFlight.get(fingerprint) === request) retriesInFlight.delete(fingerprint);
  });
  retriesInFlight.set(fingerprint, request);
  return request;
}

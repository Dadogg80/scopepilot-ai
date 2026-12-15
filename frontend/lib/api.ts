import {
  retryIdempotencyKey,
  type RetryAnswer,
  type RetryDeferral,
  type RetryReopening,
} from "@/lib/retry-key-store";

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

export type ScopeMetrics = { hours: number | null; price: string | null; currency: string | null; delivery: string | null };
export type Result = {
  scope_revision?: { base_run_id: string; requirement: Item; before: ScopeMetrics; after: ScopeMetrics };
  blocking_reasons?: string[];
  /** Optional structured contract; legacy runs may only include blocking_reasons. */
  blocking_issues?: BlockingIssue[];
  meeting_intelligence?: { requirements: Item[]; exclusions: Item[]; open_questions: Item[] };
  scope_requirements?: {
    project_overview: string;
    functional_requirements: Item[];
    out_of_scope: Item[];
    assumptions: (Item & { requires_approval: boolean })[];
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

export type ClarificationAnswer = RetryAnswer;
export type Clarification = {
  id: string;
  question: string;
  category: string;
  blocking?: boolean | null;
  aliases?: string[];
  priority: "blocking" | "important" | "optional";
  materiality: "material" | "non_critical" | "unknown";
  status: "open" | "answered" | "resolved" | "deferred" | "reopened";
  customer_answer?: string | null;
  answer_history?: { answer: string; run_id: string; created_at: string; changed?: boolean }[];
  evidence?: string[];
  sources?: { kind: string; agent: string; agent_id: string; source_item_ids?: string[]; run_id: string | null; revision: number | null; at?: string; source_quote?: string | null }[];
  events?: { kind: string; agent: string; run_id: string | null; revision: number | null; at: string; reason?: string }[];
  resolution_reason?: string | null;
  originating_agent: string;
  originating_run_id: string;
  created_at: string;
  resolved_at?: string | null;
  reopening_justification?: string | null;
  new_reason?: string | null;
  introduced_in_revision?: number;
};

export type ClarificationProgress = {
  round: number;
  new_questions: number;
  repeated_questions: number;
  resolved_questions: number;
  unresolved_material: number;
  stalled_rounds: number;
  stalled: boolean;
  escalate_to_owner: boolean;
  meaningful_progress: boolean;
};

export type Run = {
  has_contract_draft?: boolean;
  can_revalidate_proposal?: boolean;
  can_rebuild_scope_proposal?: boolean;
  can_rebuild_public_proposal?: boolean;
  proposal_rechecked_from?: string;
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
  clarifications?: Clarification[];
  clarification_progress?: ClarificationProgress | null;
  execution_metrics?: { executed: number; reused: number };
  executed_agents?: string[];
  reused_agents?: string[];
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

export type RunVisibility = "active" | "archived" | "trash";

export type RunSummary = {
  has_contract_draft?: boolean;
  visibility?: RunVisibility;
  id: string; created_at: string; status: string; customer_name: string; project_name: string;
  total_price: string | null; currency: string | null; margin_percent?: string | null; margin_status?: string | null;
  open_questions?: number;
  lineage_id?: string | null;
  parent_run_id?: string | null;
  supersedes_run_id?: string | null;
  proposal_version?: string | null;
  approval_status?: string | null;
  clarification_rounds?: number;
  open_clarifications?: number;
  new_clarifications?: number | null;
  repeated_clarifications?: number | null;
  resolved_clarifications?: number | null;
  agent_executions?: number | null;
  stalled_clarification?: boolean | null;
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
  answers: ClarificationAnswer[] = [],
  reopenings: RetryReopening[] = [],
  deferrals: RetryDeferral[] = [],
): Promise<RetryResult> {
  const effectiveTranscript = transcript === undefined
    ? sourceTranscript
    : stripPythonWhitespace(transcript);
  if (effectiveTranscript === undefined) {
    throw new Error("The source transcript is unavailable; the retry was not sent.");
  }

  const normalizedAnswers = answers
    .map(({ clarification_id, answer, complete }) => ({ clarification_id, answer: answer.trim(), complete: complete === true }))
    .filter(({ answer }) => answer.length > 0)
    .sort((left, right) => left.clarification_id.localeCompare(right.clarification_id));
  const normalizedReopenings = reopenings
    .map(({ clarification_id, reason, evidence, blocking }) => ({
      clarification_id,
      reason: reason.trim(),
      ...(evidence?.trim() ? { evidence: evidence.trim() } : {}),
      ...(blocking === undefined || blocking === null ? {} : { blocking }),
    }))
    .filter(({ reason }) => reason.length > 0)
    .sort((left, right) => left.clarification_id.localeCompare(right.clarification_id));
  const normalizedDeferrals = deferrals
    .map(({ clarification_id, reason }) => ({ clarification_id, reason: reason.trim() }))
    .filter(({ reason }) => reason.length > 0)
    .sort((left, right) => left.clarification_id.localeCompare(right.clarification_id));
  const key = await retryIdempotencyKey(
    runId,
    effectiveTranscript,
    normalizedAnswers,
    normalizedReopenings,
    normalizedDeferrals,
  );
  const fingerprint = JSON.stringify([runId, effectiveTranscript, normalizedAnswers, normalizedReopenings, normalizedDeferrals]);
  const pending = retriesInFlight.get(fingerprint);
  if (pending) return pending;

  const init: RequestInit = transcript === undefined
    && !normalizedAnswers.length
    && !normalizedReopenings.length
    && !normalizedDeferrals.length
    ? { method: "POST" }
    : json({
      ...(transcript === undefined ? {} : { transcript: effectiveTranscript }),
      ...(normalizedAnswers.length ? { answers: normalizedAnswers } : {}),
      ...(normalizedReopenings.length ? { reopenings: normalizedReopenings } : {}),
      ...(normalizedDeferrals.length ? { deferrals: normalizedDeferrals } : {}),
    });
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

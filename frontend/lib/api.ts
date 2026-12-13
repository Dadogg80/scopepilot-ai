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

export type Pricing = {
  total_price: string; total_cost: string; contribution: string; floor_price: string; ip_fee: string;
  currency: string; margin_percent: string; status: string;
};

export type Result = {
  blocking_reasons?: string[];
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
};

export type RunSummary = {
  id: string; created_at: string; status: string; customer_name: string; project_name: string;
  total_price: string | null; currency: string | null; margin_percent?: string | null; margin_status?: string | null;
  open_questions?: number;
};

export type Proposal = {
  status: string;
  approved: boolean;
  version: string;
  valid_until: string;
  required_acknowledgements: string[];
  document: string;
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

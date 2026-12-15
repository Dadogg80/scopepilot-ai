"use client";

import { useRef, useState, type FormEvent } from "react";

const employee = [
  ["gross_monthly_pay", "What is the agreed gross monthly pay before tax, in NOK?"],
  ["annual_vacation_salary_deduction", "What is the annual salary deduction for vacation, in NOK?"],
  ["annual_holiday_pay_basis", "What is the annual holiday pay basis, in NOK?"],
  ["holiday_pay_percent", "What holiday pay percentage applies?"],
  ["employer_contribution_percent", "What employer contribution percentage applies?"],
  ["annual_pension_cost", "What is the annual pension cost, in NOK?"],
  ["annual_insurance_cost", "What is the annual insurance cost, in NOK?"],
  ["annual_other_cost", "What other annual costs apply, in NOK? Enter zero if none."],
] as const;
const monthly = ["monthly_cost", "What is the agreed total monthly cost, in NOK?"] as const;
const kindPrompt = "Is this resource an employee, a contractor, or an already-complete employer cost?";
type Kind = "employee" | "contractor" | "complete_cost";
type Msg = { id: number; speaker: "Setup Agent" | "You"; text: string };
type Stage = "count" | "label" | "roles" | "capacity" | "kind" | "cost" | "review" | "batch" | "done";
const roleNames = { senior: "Senior developer", mid: "Mid-level developer", junior: "Junior developer", designer: "Designer", tester: "Tester", pm: "Project manager" } as const;
type Role = keyof typeof roleNames;
type DraftResource = { id: string; label: string; roles: Role[]; weekly_hours: string; cost: Record<string, string> };
type ResourceSummary = { id: string; label: string; roles: Role[]; weekly_hours: string; annual_cost: string; average_monthly_cost: string };
type Batch = { approval_id: string; resources: DraftResource[] };
type Reviewed = { approval_id: string; resources: ResourceSummary[]; details: { annual_components: Record<string, string>; assumptions: Record<string, string> }[]; review_token: string; saved: false };
const labelPrompt = "What internal label should we use for this resource? You do not need to enter a name.";

const kinds: Record<Kind, string> = {
  employee: "Employee", contractor: "Contractor", complete_cost: "Already-complete employer cost",
};

async function post(path: string, payload: object): Promise<unknown> {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json", "x-scopepilot-client": "web" },
    cache: "no-store", signal: AbortSignal.timeout(50_000), body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error();
  return await response.json();
}

export function SetupCostConversation({ saveEnabled = false }: { saveEnabled?: boolean }) {
  const [stage, setStage] = useState<Stage>("count");
  const [count, setCount] = useState(0);
  const [resource, setResource] = useState(1);
  const [kind, setKind] = useState<Kind>("employee");
  const [fieldIndex, setFieldIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [profile, setProfile] = useState<{ label: string; roles: Role[]; weekly_hours: string }>({ label: "", roles: [], weekly_hours: "" });
  const [completed, setCompleted] = useState<Record<number, DraftResource>>({});
  const [batch, setBatch] = useState<Batch>();
  const [reviewed, setReviewed] = useState<Reviewed>();
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState<ResourceSummary[]>();
  const [savedCount, setSavedCount] = useState(0);
  const [text, setText] = useState("");
  const [questions, setQuestions] = useState(false);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const serial = useRef(1);
  const gate = useRef(false);
  const [messages, setMessages] = useState<Msg[]>([
    { id: 0, speaker: "Setup Agent", text: "How many resources should we work through? You can ask me a question at any point." },
  ]);
  const fields = kind === "employee" ? employee : [monthly];
  const [key] = fields[fieldIndex] ?? monthly;
  const activeStep = stage === "cost" ? key : stage === "done" || stage === "batch" ? "review" : stage;
  function add(speaker: Msg["speaker"], content: string) {
    const entry = { id: serial.current++, speaker, text: content };
    setMessages((old) => [...old, entry]);
  }
  function begin(next: number) {
    setResource(next);
    setFieldIndex(0);
    setAnswers({});
    setStage(saveEnabled ? "label" : "kind");
    setProfile({ label: "", roles: [], weekly_hours: "" });
    setText("");
    setProblem("");
    add("Setup Agent", `Resource ${next} of ${count}. ${saveEnabled ? labelPrompt : kindPrompt}`);
  }
  function chooseKind(next: Kind) {
    if (busy || stage !== "kind") return;
    setKind(next);
    setStage("cost");
    add("You", kinds[next]);
    add("Setup Agent", next === "employee" ? employee[0][1] : monthly[1]);
  }

  async function calculate(values: Record<string, string>) {
    if (gate.current) return;
    gate.current = true;
    setBusy(true);
    setProblem("");
    try {
      const data = await post("/api/setup/resource-cost/preview", { kind, currency: "NOK", ...values }) as Record<string, unknown>;
      if (data?.currency !== "NOK" || data?.saved !== false ||
        typeof data.average_monthly_cost !== "string" || !/^\d{1,11}\.\d{2}$/.test(data.average_monthly_cost) ||
        typeof data.annual_cost !== "string" || !/^\d{1,11}\.\d{2}$/.test(data.annual_cost)) throw new Error();
      add("Setup Agent", `Resource ${resource}: NOK ${data.average_monthly_cost} per month on average, and NOK ${data.annual_cost} per year. Nothing is saved or applied to pricing.`);
      if (saveEnabled) {
        setCompleted((old) => ({ ...old, [resource]: {
          id: old[resource]?.id ?? crypto.randomUUID(), ...profile, cost: { kind, currency: "NOK", ...values },
        } }));
      }
      setAnswers({});
      setStage("review");
    } catch {
      setProblem("The calculation could not be completed. Nothing was saved. Retry or re-enter the resource's answers.");
      setStage("review");
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }

  async function reviewBatch() {
    if (gate.current || !saveEnabled) return;
    gate.current = true;
    setBusy(true);
    setProblem("");
    const draft = batch ?? { approval_id: crypto.randomUUID(), resources: Object.values(completed) };
    setBatch(draft);
    try {
      const result = await post("/api/setup/resources/review", draft) as Reviewed;
      if (result.saved !== false || result.approval_id !== draft.approval_id ||
          result.resources.length !== count || result.details.length !== count || !/^[a-f0-9]{64}$/.test(result.review_token)) throw new Error();
      setReviewed(result);
      setConfirmed(false);
      setStage("batch");
      add("Setup Agent", "Here is the full review. Check the profiles and costs, then confirm if you want to save them.");
    } catch {
      setProblem("I could not prepare the review. Nothing was saved. Try again.");
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }

  async function saveBatch() {
    if (!batch || !reviewed || !confirmed || gate.current) return;
    gate.current = true;
    setBusy(true);
    setProblem("");
    try {
      const result = await post("/api/setup/resources/approve", { draft: batch, review_token: reviewed.review_token, confirmed: true }) as { saved?: boolean; approval_id?: string; count?: number };
      if (result.saved !== true || result.approval_id !== batch.approval_id || result.count !== count) throw new Error();
      setSavedCount(result.count);
      setSaved(reviewed.resources);
      setBatch(undefined);
      setReviewed(undefined);
      setCompleted({});
      setAnswers({});
      setStage("done");
      add("Setup Agent", "Your approved resources are saved. No offer prices were changed.");
    } catch {
      setProblem("Saving could not be confirmed. Try again with the same review to avoid duplicates.");
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }

  async function loadSaved() {
    if (gate.current || !saveEnabled) return;
    gate.current = true;
    setBusy(true);
    setProblem("");
    try {
      const reply = await fetch("/api/setup/resources", {
        headers: { "x-scopepilot-client": "web" }, cache: "no-store", signal: AbortSignal.timeout(20_000),
      });
      if (!reply.ok) throw new Error();
      const data = await reply.json() as { resources?: ResourceSummary[] };
      if (!Array.isArray(data.resources)) throw new Error();
      setSaved(data.resources);
    } catch {
      setProblem("Saved resources are unavailable.");
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (gate.current) return;
    setProblem("");
    const value = text.trim();
    if (!value) return;
    if (questions) {
      if (!/^[A-Za-zÀ-ÖØ-öø-ÿ\u0100-\u024F ?,.'’()-]{3,240}$/.test(value)) {
        setProblem("Use a general question. Enter amounts only when answering a cost question.");
        return;
      }
      setText("");
      add("You", value);
      gate.current = true;
      setBusy(true);
      try {
        const data = await post("/api/setup/resource-cost/question", { step: activeStep, question: value }) as Record<string, unknown>;
        if (typeof data?.reply !== "string" || !data.reply.trim() || data.reply.length > 1000) throw new Error();
        add("Setup Agent", data.reply);
      } catch {
        setProblem("Setup Agent could not answer just now. You can keep going with your answers.");
      } finally {
        gate.current = false;
        setBusy(false);
      }
      return;
    }
    if (stage === "count") {
      if (!/^(?:[1-9]|1[0-9]|20)$/.test(value)) {
        setProblem("Enter a number from 1 to 20.");
        return;
      }
      setCount(Number(value));
      setStage(saveEnabled ? "label" : "kind");
      setText("");
      add("You", value);
      add("Setup Agent", `Resource 1 of ${value}. ${saveEnabled ? labelPrompt : kindPrompt}`);
    } else if (stage === "label") {
      if (!/^[^\u0000-\u001F\u007F]{1,64}$/.test(value)) {
        setProblem("Enter an internal label of up to 64 characters.");
        return;
      }
      setProfile((old) => ({ ...old, label: value }));
      setText("");
      add("You", "Label entered.");
      add("Setup Agent", "What roles can this resource cover? Choose all that apply.");
      setStage("roles");
    } else if (stage === "capacity") {
      const hours = value.replace(",", ".");
      if (!/^(?:0|[1-9][0-9]{0,2})(?:\.\d{1,2})?$/.test(hours) || Number(hours) <= 0 || Number(hours) > 168) {
        setProblem("Enter weekly capacity above zero and at most 168 hours.");
        return;
      }
      setProfile((old) => ({ ...old, weekly_hours: hours }));
      setText("");
      add("You", "Capacity entered.");
      add("Setup Agent", kindPrompt);
      setStage("kind");
    } else if (stage === "cost") {
      const decimal = value.replace(",", ".");
      const percent = key.endsWith("_percent");
      const valid = percent ? /^(?:0|[1-9][0-9]{0,2})(?:\.\d{1,4})?$/.test(decimal) && Number(decimal) <= 100
        : /^(?:0|[1-9][0-9]{0,8})(?:\.\d{1,2})?$/.test(decimal);
      if (!valid) {
        setProblem("Enter a number without currency symbols or spaces. For help, choose Ask a question.");
        return;
      }
      const next = { ...answers, [key]: decimal };
      setAnswers(next);
      setText("");
      add("You", percent ? "Rate entered." : "Amount entered.");
      if (fieldIndex + 1 === fields.length) {
        await calculate(next);
      } else {
        setFieldIndex(fieldIndex + 1);
        add("Setup Agent", fields[fieldIndex + 1][1]);
      }
    }
  }

  const answering = ["count", "cost", "label", "capacity"].includes(stage);
  return <section className="card grid gap-4" aria-labelledby="setup-cost-chat-heading">
    <div>
      <h2 id="setup-cost-chat-heading">Chat with Setup Agent</h2>
      <p className="help">Work through one resource at a time. {saveEnabled ? "Nothing is saved until you review and explicitly confirm the batch." : "This conversation is a preview and does not save anything."}</p>
    </div>
    <ol className="grid max-h-96 gap-3 overflow-auto" role="log" aria-label="Setup conversation">
      {messages.map(({id, speaker, text: message}) => <li key={id}><strong>{speaker}: </strong>{message}</li>)}
    </ol>
    {stage === "roles" && !questions && <fieldset className="grid gap-2">
      <legend>Professional roles</legend>
      <div className="flex flex-wrap gap-3">
        {(Object.entries(roleNames) as [Role, string][]).map(([id, label]) => <label key={id} className="flex items-center gap-1">
          <input type="checkbox" checked={profile.roles.includes(id)} onChange={(event) => {
            setProfile((old) => ({ ...old, roles: event.target.checked ? [...old.roles, id] : old.roles.filter((x) => x !== id) }));
          }} /> {label}
        </label>)}
      </div>
      <button type="button" className="secondary justify-self-start" disabled={!profile.roles.length} onClick={() => {
        add("You", "Roles selected.");
        add("Setup Agent", "How many hours does this person have available per week across all roles?");
        setStage("capacity");
      }}>Continue with selected roles</button>
    </fieldset>}
    {stage === "kind" && !questions && <div className="flex flex-wrap gap-2" aria-label="Select resource type">
      {(Object.entries(kinds) as [Kind, string][]).map(([id, label]) => <button type="button" key={id} className="secondary min-h-11" onClick={() => chooseKind(id)}>{label}</button>)}
    </div>}
    <div className="flex flex-wrap gap-2">
      <button type="button" className="secondary min-h-11" disabled={busy} onClick={() => { setQuestions(!questions); setText(""); setProblem(""); }}>
        {questions ? "Return to Setup" : "Ask a question"}
      </button>
      {stage === "review" && !busy && !!Object.keys(answers).length &&
        <button type="button" className="secondary min-h-11" onClick={() => void calculate(answers)}>Retry calculation</button>}
      {stage === "review" && !busy && <button type="button" className="secondary min-h-11" onClick={() => { setBatch(undefined); setReviewed(undefined); begin(resource); }}>Re-enter this resource</button>}
      {stage === "review" && !busy && !Object.keys(answers).length && <button type="button" className="primary min-h-11" onClick={() => {
        if (saveEnabled && Object.keys(completed).length === count) void reviewBatch();
        else if (resource < count) begin(resource + 1);
        else if (saveEnabled) void reviewBatch();
        else { setStage("done"); add("Setup Agent", "That completes the preview. No resource or rate has been saved."); }
      }}>{(saveEnabled && Object.keys(completed).length === count) ? "Review all resources" : resource < count ? "Next resource" : "Finish preview"}</button>}
      {saveEnabled && <button type="button" className="secondary min-h-11" disabled={busy} onClick={() => void loadSaved()}>View saved resources</button>}
    </div>
    {(questions || answering) && <form onSubmit={submit} autoComplete="off" className="grid gap-2">
      <label htmlFor="setup-cost-chat-input" className="font-medium">{questions ? "Your question" : "Your answer"}</label>
      {questions && <p className="help" id="setup-cost-question-help">General questions go to Setup Agent. Do not enter names, salary amounts, or identifying information here.</p>}
      <input id="setup-cost-chat-input" disabled={busy} maxLength={questions ? 240 : stage === "label" ? 64 : 14}
        inputMode={questions || stage === "label" ? "text" : "decimal"} aria-describedby={questions ? "setup-cost-question-help" : undefined}
        value={text} onChange={(event) => setText(event.target.value)} />
      <button type="submit" className="primary min-h-11 justify-self-start" disabled={busy}>
        {busy ? "Working…" : questions ? "Ask Setup Agent" : "Send answer"}
      </button>
    </form>}
    {stage === "batch" && reviewed && <div className="grid gap-3" aria-label="Review resource costs">
      {reviewed.resources.map((row, index) => <details key={row.id} className="card" open>
        <summary>{row.label}: NOK {row.average_monthly_cost} per month</summary>
        <p>{row.weekly_hours} hours per week. Roles: {row.roles.map((role) => roleNames[role]).join(", ")}.</p>
        <p>Annual cost: NOK {row.annual_cost}</p>
        <dl>{Object.entries(reviewed.details[index].annual_components).map(([key, amount]) =>
          <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>NOK {amount}</dd></div>)}</dl>
        <details><summary>Calculation inputs</summary>
          <dl>{Object.entries(reviewed.details[index].assumptions).map(([key, value]) =>
            <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{value}</dd></div>)}</dl>
        </details>
        <button type="button" className="secondary" disabled={busy} onClick={() => {
          setBatch(undefined); setReviewed(undefined); setConfirmed(false); setQuestions(false); begin(index + 1);
        }}>Re-enter {row.label}</button>
      </details>)}
      <label><input type="checkbox" checked={confirmed} disabled={busy} onChange={(event) => setConfirmed(event.target.checked)} /> I reviewed these resource profiles and costs.</label>
      <button type="button" className="primary justify-self-start" disabled={!confirmed || busy} onClick={() => void saveBatch()}>Confirm and save resources</button>
    </div>}
    {savedCount > 0 && <p role="status">Saved resources: {savedCount}. This does not activate prices or affect quotes.</p>}
    {saved && <section aria-label="Saved resource list">
      <h3>Saved resources</h3>
      {saved.length ? <ul>{saved.map((row) => <li key={row.id}>{row.label}: NOK {row.average_monthly_cost} per month</li>)}</ul> : <p>No saved resources.</p>}
    </section>}
    {busy && <p role="status">Working…</p>}
    {problem && <p role="alert" className="text-bad">{problem}</p>}
  </section>;
}

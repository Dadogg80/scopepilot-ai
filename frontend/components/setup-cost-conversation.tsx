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
type Stage = "count" | "kind" | "cost" | "review" | "done";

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

export function SetupCostConversation() {
  const [stage, setStage] = useState<Stage>("count");
  const [count, setCount] = useState(0);
  const [resource, setResource] = useState(1);
  const [kind, setKind] = useState<Kind>("employee");
  const [fieldIndex, setFieldIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, string>>({});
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
  const activeStep = stage === "cost" ? key : stage === "done" ? "review" : stage;
  function add(speaker: Msg["speaker"], content: string) {
    const entry = { id: serial.current++, speaker, text: content };
    setMessages((old) => [...old, entry]);
  }
  function begin(next: number) {
    setResource(next);
    setFieldIndex(0);
    setAnswers({});
    setStage("kind");
    setText("");
    setProblem("");
    add("Setup Agent", `Resource ${next} of ${count}. ${kindPrompt}`);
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
      setStage("kind");
      setText("");
      add("You", value);
      add("Setup Agent", `Resource 1 of ${value}. ${kindPrompt}`);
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

  const answering = stage === "count" || stage === "cost";
  return <section className="card grid gap-4" aria-labelledby="setup-cost-chat-heading">
    <div>
      <h2 id="setup-cost-chat-heading">Chat with Setup Agent</h2>
      <p className="help">Work through one resource at a time. This conversation is a preview and does not save anything.</p>
    </div>
    <ol className="grid max-h-96 gap-3 overflow-auto" role="log" aria-label="Setup conversation">
      {messages.map(({id, speaker, text: message}) => <li key={id}><strong>{speaker}: </strong>{message}</li>)}
    </ol>
    {stage === "kind" && !questions && <div className="flex flex-wrap gap-2" aria-label="Select resource type">
      {(Object.entries(kinds) as [Kind, string][]).map(([id, label]) => <button type="button" key={id} className="secondary min-h-11" onClick={() => chooseKind(id)}>{label}</button>)}
    </div>}
    <div className="flex flex-wrap gap-2">
      <button type="button" className="secondary min-h-11" disabled={busy} onClick={() => { setQuestions(!questions); setText(""); setProblem(""); }}>
        {questions ? "Return to Setup" : "Ask a question"}
      </button>
      {stage === "review" && !busy && !!Object.keys(answers).length &&
        <button type="button" className="secondary min-h-11" onClick={() => void calculate(answers)}>Retry calculation</button>}
      {stage === "review" && !busy && <button type="button" className="secondary min-h-11" onClick={() => begin(resource)}>Re-enter this resource</button>}
      {stage === "review" && !busy && !Object.keys(answers).length && <button type="button" className="primary min-h-11" onClick={() => {
        if (resource < count) begin(resource + 1);
        else { setStage("done"); add("Setup Agent", "That completes the preview. No resource or rate has been saved."); }
      }}>{resource < count ? "Next resource" : "Finish preview"}</button>}
    </div>
    {(questions || answering) && <form onSubmit={submit} autoComplete="off" className="grid gap-2">
      <label htmlFor="setup-cost-chat-input" className="font-medium">{questions ? "Your question" : "Your answer"}</label>
      {questions && <p className="help" id="setup-cost-question-help">General questions go to Setup Agent. Do not enter names, salary amounts, or identifying information here.</p>}
      <input id="setup-cost-chat-input" disabled={busy} maxLength={questions ? 240 : 14}
        inputMode={questions ? "text" : "decimal"} aria-describedby={questions ? "setup-cost-question-help" : undefined}
        value={text} onChange={(event) => setText(event.target.value)} />
      <button type="submit" className="primary min-h-11 justify-self-start" disabled={busy}>
        {busy ? "Working…" : questions ? "Ask Setup Agent" : "Send answer"}
      </button>
    </form>}
    {busy && <p role="status">Working…</p>}
    {problem && <p role="alert" className="text-bad">{problem}</p>}
  </section>;
}

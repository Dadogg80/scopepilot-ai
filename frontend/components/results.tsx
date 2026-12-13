import { Chip, Document, MarginGauge } from "@/components/ui";
import { Bars, hoursByRole, PriceSplit } from "@/components/charts";
import type { Result } from "@/lib/api";
import { ROLE } from "@/lib/roles";

function List({ title, items }: { title: string; items: { id: string; text: string }[] }) {
  return (
    <div>
      <h3>{title} <span className="help">({items.length})</span></h3>
      {items.length ? <ul className="list-disc pl-5">{items.map((i) => <li key={i.id}>{i.text}</li>)}</ul> : <p className="help">None.</p>}
    </div>
  );
}

/** One bar per assignment, on a row per role. */
export function Gantt({ plan }: { plan: NonNullable<Result["resource_plan"]> }) {
  const { start_date, end_date } = plan.timeline;
  if (!start_date || !end_date || !plan.assignments?.length) return <p className="help">No timeline.</p>;
  const day = (d: string) => Date.parse(d) / 86_400_000;
  const total = day(end_date) - day(start_date) + 1;
  return (
    <div>
      {[...new Set(plan.assignments.map((a) => a.role))].map((role) => (
        <div key={role} className="grid grid-cols-[9rem_1fr] items-center gap-3 py-1">
          <span className="text-sm">{ROLE[role] ?? role}</span>
          <div className="relative h-5 rounded bg-paper">
            {plan.assignments!.filter((a) => a.role === role).map((a) => (
              <span key={a.task_id} title={`${a.hours} h, ${a.start_date} to ${a.end_date}`} className="absolute inset-y-0.5 rounded bg-accent"
                style={{ left: `${((day(a.start_date) - day(start_date)) / total) * 100}%`, width: `${((day(a.end_date) - day(a.start_date) + 1) / total) * 100}%` }} />
            ))}
          </div>
        </div>
      ))}
      <p className="help flex justify-between pl-[9.75rem]"><span>{start_date}</span><span>{end_date}</span></p>
    </div>
  );
}

/** The result of one step, or null while there is none. */
export function stepResult(name: string, result: Result | null): React.ReactNode {
  if (!result) return null;
  switch (name) {
    case "meeting-intelligence-agent": {
      const m = result.meeting_intelligence;
      return m && <div className="space-y-3"><List title="Requirements" items={m.requirements} /><List title="Exclusions" items={m.exclusions} /><List title="Open questions" items={m.open_questions} /></div>;
    }
    case "scope-requirements-agent": {
      const s = result.scope_requirements;
      return s && <div className="space-y-3"><p>{s.project_overview}</p><List title="Requirements" items={s.functional_requirements} /><List title="Out of scope" items={s.out_of_scope} /><List title="Assumptions" items={s.assumptions} /></div>;
    }
    case "solution-architect-agent": {
      const a = result.solution_architecture;
      return a && (
        <div className="space-y-3">
          <p>{a.architecture_summary}</p>
          <table className="data"><thead><tr><th>Requirement</th><th>Decision</th><th>Why</th></tr></thead>
            <tbody>{a.requirement_mapping.map((m) => (
              <tr key={m.requirement_id}><td>{m.requirement_id}</td>
                <td className="whitespace-nowrap font-medium">{m.decision === "reuse" ? `Reuse ${m.component_id}` : "New build"}</td>
                <td>{m.rationale}</td></tr>
            ))}</tbody></table>
        </div>
      );
    }
    case "estimation-agent": {
      const e = result.estimation;
      return e && (
        <div className="space-y-4">
        <Bars rows={hoursByRole(e.tasks)} unit="h" />
        <table className="data"><thead><tr><th>Task</th><th>Role</th><th>Type</th><th>Hours</th></tr></thead>
          <tbody>
            {e.tasks.map((t) => <tr key={t.id}><td>{t.name}</td><td>{ROLE[t.role] ?? t.role}</td><td>{t.type === "reuse" ? "Reuse" : "New"}</td><td className="tabular-nums">{t.hours}</td></tr>)}
            <tr><th colSpan={3}>Total before buffer</th><th className="tabular-nums">{e.totals.new_build_hours + e.totals.reuse_hours}</th></tr>
          </tbody></table>
        </div>
      );
    }
    case "resource-planning-agent": {
      const p = result.resource_plan;
      return p && <div className="space-y-2"><Gantt plan={p} />{!!result.resource_plan_problems?.length && <p className="text-bad">The plan failed its checks and is not used: {result.resource_plan_problems.join("; ")}</p>}</div>;
    }
    case "financial-agent": {
      const f = result.financial;
      return f && (
        <div className="space-y-3">
          <p className="help">Internal. Never shown to the customer.</p>
          <p>Price <strong className="tabular-nums">{f.pricing.currency} {f.pricing.total_price}</strong></p>
          <MarginGauge percent={f.pricing.margin_percent} status={f.pricing.status} />
          <PriceSplit cost={f.pricing.total_cost} contribution={f.pricing.contribution} currency={f.pricing.currency} />
          {f.assessment?.summary && <p>{f.assessment.summary}</p>}
        </div>
      );
    }
    case "risk-quality-agent": {
      const r = result.risk_quality;
      return r && (
        <ul className="space-y-2">
          {r.findings.map((f) => <li key={f.id} className="flex items-start gap-2"><Chip status={f.severity} /><span>{f.description}{f.recommended_measure && <span className="help block">{f.recommended_measure}</span>}</span></li>)}
          {!r.findings.length && <li className="help">No findings.</li>}
        </ul>
      );
    }
    case "proposal-agent": {
      const p = result.proposal;
      if (p?.document) return <div className="max-h-96 overflow-auto bg-paper p-3"><Document text={p.document} compact /></div>;
      return p?.problems && <p className="text-bad">{p.problems.join("; ")}</p>;
    }
    default:
      return null;
  }
}

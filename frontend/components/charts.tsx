import { ROLE } from "@/lib/roles";

export function Kpi({ label, value, note }: { label: string; value: React.ReactNode; note?: string }) {
  return (
    <div className="card">
      <p className="help">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums">{value}</p>
      {note && <p className="help mt-1">{note}</p>}
    </div>
  );
}

/** Labelled horizontal bars, longest is full width. */
export function Bars({ rows, unit }: { rows: { label: string; value: number }[]; unit: string }) {
  const most = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2">
      {rows.map((r, i) => (
        <li key={`${r.label}-${i}`} className="grid grid-cols-[minmax(7rem,11rem)_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate">{r.label}</span>
          <span className="h-3 rounded-full bg-line"><span className="block h-3 rounded-full bg-accent" style={{ width: `${(r.value / most) * 100}%` }} /></span>
          <span className="tabular-nums">{unit} {r.value.toLocaleString("en")}</span>
        </li>
      ))}
    </ul>
  );
}

export function hoursByRole(tasks: { role: string; hours: number }[]) {
  const total: Record<string, number> = {};
  for (const task of tasks) total[task.role] = (total[task.role] ?? 0) + task.hours;
  return Object.entries(total).map(([role, value]) => ({ label: ROLE[role] ?? role, value })).sort((a, b) => b.value - a.value);
}

/** How the price divides into cost and contribution. Internal only. */
export function PriceSplit({ cost, contribution, currency }: { cost: string; contribution: string; currency: string }) {
  const parts = [Number(cost), Math.max(0, Number(contribution))];
  const share = (parts[0] / (parts[0] + parts[1] || 1)) * 100;
  return (
    <div>
      <div role="img" aria-label={`Cost ${currency} ${cost}, contribution ${currency} ${contribution}`} className="flex h-4 overflow-hidden rounded-full">
        <span className="bg-muted" style={{ width: `${share}%` }} />
        <span className="flex-1 bg-accent" />
      </div>
      <p className="help mt-1 flex justify-between gap-2"><span>Cost {currency} {cost}</span><span>Contribution {currency} {contribution}</span></p>
    </div>
  );
}

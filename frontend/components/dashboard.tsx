import Link from "next/link";
import { Chip } from "@/components/ui";
import { attention, currentProposals, funnel, marginHealth, proposalStatus } from "@/lib/dashboard";
import type { RunSummary } from "@/lib/api";

/** A failed new run must not hide documents already produced for the project. */
export function ProjectDocumentLinks({ runs }: { runs: RunSummary[] }) {
  const proposal = currentProposals(runs)[0];
  const contract = runs.find((run) => run.has_contract_draft && proposalStatus(run) === "approved");
  if (!proposal && !contract) return null;
  const label = proposal && proposalStatus(proposal) === "awaiting_approval" ? "Review proposal" : "Open proposal";
  const version = (run: RunSummary) => run.proposal_version ? ` v${run.proposal_version}` : "";
  return (
    <div role="group" aria-label="Project documents" className="mt-4 flex flex-wrap gap-3">
      {proposal && (
        <Link href={`/runs/${proposal.id}/review`} className="inline-flex min-h-11 items-center rounded-lg border border-line px-3 text-sm font-semibold">
          {`${label}${version(proposal)}`}
        </Link>
      )}
      {contract && (
        <Link href={`/runs/${contract.id}/contract`} className="inline-flex min-h-11 items-center rounded-lg border border-line px-3 text-sm font-semibold">
          {`Open contract draft${version(contract)}`}
        </Link>
      )}
    </div>
  );
}

/** What needs the owner now, as links straight to the right page. */
export function AttentionQueue({ runs }: { runs: RunSummary[] }) {
  const items = attention(runs);
  return (
    <section aria-labelledby="attention" className="card space-y-3">
      <h2 id="attention">Needs your attention {!!items.length && <span className="help">({items.length})</span>}</h2>
      {!items.length && <p className="help">Nothing needs you right now.</p>}
      <ul className="space-y-2">
        {items.map(({ run, action, href, detail }) => (
          <li key={run.id}>
            <Link href={href} className="lift flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line px-4 py-3">
              <Chip status={run.status} />
              <span className="min-w-0 flex-[1_1_10rem]">
                <strong className="block truncate">{run.customer_name || "Unnamed"}</strong>
                <span className="help block truncate">{[run.project_name, detail].filter(Boolean).join(" · ")}</span>
              </span>
              <span className="font-semibold text-accent">{action} →</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** From started runs to approved proposals. */
export function Funnel({ runs }: { runs: RunSummary[] }) {
  const stages = funnel(runs);
  const most = Math.max(1, stages[0].count);
  return (
    <section aria-labelledby="funnel" className="card space-y-3">
      <h2 id="funnel">Pipeline</h2>
      <ol className="space-y-3">
        {stages.map((stage) => (
          <li key={stage.label}>
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span>{stage.label}</span>
              <span className="tabular-nums"><strong>{stage.count}</strong>{stage.value && <span className="help"> · {stage.value}</span>}</span>
            </div>
            <div aria-hidden className="mt-1 h-3 rounded-full bg-line"><div className="h-3 rounded-full bg-accent" style={{ width: `${(stage.count / most) * 100}%` }} /></div>
          </li>
        ))}
      </ol>
      <p className="help">Prices excl. VAT, per currency.</p>
    </section>
  );
}

const FILL = { green: "bg-ok-fill", yellow: "bg-warn-fill", red: "bg-bad-fill" } as const;

/** How many proposals sit in each margin band. Internal. */
export function MarginHealth({ runs }: { runs: RunSummary[] }) {
  const health = marginHealth(runs);
  const total = health.green + health.yellow + health.red;
  return (
    <section aria-labelledby="margin" className="card space-y-3">
      <h2 id="margin">Margin health <span className="help">Internal</span></h2>
      {!total && <p className="help">No priced runs yet.</p>}
      {total > 0 && (
        <>
          <div role="img" aria-label={`${health.green} green, ${health.yellow} yellow, ${health.red} red`} className="flex h-4 overflow-hidden rounded-full bg-line">
            {(["green", "yellow", "red"] as const).map((band) => health[band] > 0 && <span key={band} className={FILL[band]} style={{ width: `${(health[band] / total) * 100}%` }} />)}
          </div>
          <ul className="flex flex-wrap gap-4 text-sm">
            {(["green", "yellow", "red"] as const).map((band) => <li key={band} className="flex items-center gap-2"><Chip status={band} /><span className="tabular-nums">{health[band]}</span></li>)}
          </ul>
          <p className="help">Red below 25 %, yellow below 35 %. Red and yellow need your explicit acceptance.</p>
        </>
      )}
    </section>
  );
}

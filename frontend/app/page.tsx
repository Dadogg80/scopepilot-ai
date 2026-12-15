import Link from "next/link";
import { LegacyDashboardLink } from "@/components/legacy-dashboard-link";

const steps = [
  { number: "01", title: "Prepare the conversation", description: "Start with a meeting guide that helps you explore the customer's goals, needs and constraints." },
  { number: "02", title: "Capture what matters", description: "Record a meeting, upload audio or paste a transcript. Review the conversation before starting a run." },
  { number: "03", title: "Shape the plan", description: "Turn the meeting into a structured scope, estimates and a resource plan, with open questions and risks made visible." },
  { number: "04", title: "Review the proposal", description: "Bring the work together in a proposal draft. Review the details and make the final decision yourself." },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-[#f7f8f6] text-[#172d2a]">
      <LegacyDashboardLink />
      <a href="#content" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded-md focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <header className="mx-auto flex max-w-6xl items-center px-6 py-7 sm:px-10">
        <span className="flex items-center gap-3 font-semibold tracking-tight">
          <span aria-hidden="true" className="flex size-9 items-center justify-center rounded-xl bg-[#17483f] text-white">S</span>
          ScopePilot AI
        </span>
      </header>

      <main id="content">
        <section className="mx-auto max-w-6xl px-6 pb-20 pt-12 sm:px-10 sm:pb-28 sm:pt-20">
          <p className="text-sm font-semibold uppercase tracking-[0.16em] text-[#326e60]">From conversation to clarity</p>
          <h1 className="mt-5 max-w-3xl text-4xl font-semibold leading-[1.12] tracking-tight sm:text-6xl">
            A clearer path from meeting to proposal.
          </h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-[#4c625d]">
            ScopePilot helps you turn a customer conversation into a considered plan and proposal, with room for your judgment at every step.
          </p>
          <Link href="/workspace" prefetch={false} className="mt-9 inline-flex min-h-12 items-center rounded-lg bg-[#17483f] px-6 py-3 font-semibold text-white hover:bg-[#236455] focus-visible:outline-[#17483f]">
            Open workspace <span aria-hidden="true" className="ml-3">→</span>
          </Link>
        </section>

        <section aria-labelledby="how-it-works" className="border-y border-[#dce6e0] bg-white">
          <div className="mx-auto max-w-6xl px-6 py-16 sm:px-10 sm:py-20">
            <p className="text-sm font-semibold uppercase tracking-[0.16em] text-[#326e60]">How it works</p>
            <h2 id="how-it-works" className="mt-3 text-3xl tracking-tight sm:text-4xl">One connected workflow.</h2>
            <p className="mt-4 max-w-2xl text-base leading-7 text-[#4c625d]">Move from the first questions to a proposal you can review, without losing the context along the way.</p>
            <ol className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {steps.map((step) => (
                <li key={step.number} className="rounded-2xl border border-[#dce6e0] bg-[#f7f9f7] p-6">
                  <span className="text-sm font-semibold text-[#326e60]">{step.number}</span>
                  <h3 className="mt-5 text-lg">{step.title}</h3>
                  <p className="mt-3 leading-7 text-[#4c625d]">{step.description}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
        <section className="mx-auto max-w-6xl px-6 py-16 sm:px-10 sm:py-20">
          <h2 className="text-2xl tracking-tight">Your expertise stays in the lead.</h2>
          <p className="mt-4 max-w-2xl text-base leading-7 text-[#4c625d]">ScopePilot supports preparation and drafting. You review the output, resolve questions and decide what to share.</p>
        </section>
      </main>
      <footer className="mx-auto max-w-6xl border-t border-[#dce6e0] px-6 py-7 text-sm text-[#4c625d] sm:px-10">ScopePilot AI</footer>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Document, ErrorNote } from "@/components/ui";
import { api, json } from "@/lib/api";
import { download } from "@/lib/download";

export default function Contract() {
  const { id } = useParams<{ id: string }>();
  return <ContractDraft key={id} id={id} />;
}

function ContractDraft({ id }: { id: string }) {
  const [orgNo, setOrgNo] = useState("");
  const [address, setAddress] = useState("");
  const [contract, setContract] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<{ document: string | null }>(`/runs/${id}/contract`, { signal: controller.signal }).then(
      ({ document }) => {
        if (!controller.signal.aborted) {
          setContract(document);
          setLoaded(true);
        }
      },
      (problem: Error) => {
        if (!controller.signal.aborted) setLoadError(problem.message);
      },
    );
    return () => controller.abort();
  }, [id, attempt]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const reply = await api<{ document: string }>(`/runs/${id}/contract`, json({ customer_org_no: orgNo, customer_address: address }));
      setContract(reply.document);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not save the contract draft.");
    } finally {
      setBusy(false);
    }
  }

  const form = (
    <form onSubmit={create} className="grid gap-4 sm:grid-cols-2">
      <label>Customer registration number<input value={orgNo} onChange={(e) => setOrgNo(e.target.value)} className="mt-1 w-full" /></label>
      <label>Customer address<input value={address} onChange={(e) => setAddress(e.target.value)} className="mt-1 w-full" /></label>
      <p className="help sm:col-span-2">{contract
        ? "Enter both customer details before updating. Leaving a field empty replaces its value with “to be completed”."
        : "If left empty, the draft will say “to be completed”."}</p>
      <button type="submit" disabled={busy} className="sm:justify-self-start">{contract ? "Update the draft" : "Create contract draft"}</button>
    </form>
  );

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="no-print space-y-5">
        <Link href={`/runs/${id}/review`} className="underline">Back to the proposal</Link>
        <h1>Contract draft</h1>
        {!loaded && !loadError && <p role="status">Loading the saved contract draft…</p>}
        {loadError && (
          <div className="space-y-2">
            <ErrorNote>{loadError}</ErrorNote>
            <button className="secondary" onClick={() => { setLoadError(""); setAttempt((value) => value + 1); }}>Try loading again</button>
          </div>
        )}
        {loaded && (contract !== null ? (
          <>
            <div role="status" className="card flex flex-wrap items-center gap-3 !border-2 !border-accent">
              <div className="mr-auto"><h2>Saved contract draft</h2><p className="help">It requires legal review and has not been sent.</p></div>
              <button className="secondary" onClick={() => download(contract, "contract-draft.md")}>Download .md</button>
              <button className="secondary" onClick={() => window.print()}>Print or save as PDF</button>
            </div>
            <details className="card">
              <summary className="cursor-pointer font-semibold">Edit customer details</summary>
              <div className="mt-4">{form}</div>
            </details>
          </>
        ) : <div className="card">{form}</div>)}
        {error && <ErrorNote>{error}</ErrorNote>}
      </div>
      {contract && <Document text={contract} />}
    </div>
  );
}

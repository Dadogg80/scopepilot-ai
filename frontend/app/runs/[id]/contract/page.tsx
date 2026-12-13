"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Document, ErrorNote } from "@/components/ui";
import { api, json } from "@/lib/api";
import { download } from "@/lib/download";

export default function Contract() {
  const { id } = useParams<{ id: string }>();
  const [orgNo, setOrgNo] = useState("");
  const [address, setAddress] = useState("");
  const [contract, setContract] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const reply = await api<{ document: string }>(`/runs/${id}/contract`, json({ customer_org_no: orgNo, customer_address: address }));
      setContract(reply.document);
    } catch (problem) {
      setError((problem as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="no-print space-y-5">
        <Link href={`/runs/${id}/review`} className="underline">Back to the proposal</Link>
        <h1>Contract draft</h1>
        <form onSubmit={create} className="card grid gap-4 sm:grid-cols-2">
          <label>Customer registration number<input value={orgNo} onChange={(e) => setOrgNo(e.target.value)} className="mt-1 w-full" /></label>
          <label>Customer address<input value={address} onChange={(e) => setAddress(e.target.value)} className="mt-1 w-full" /></label>
          <p className="help sm:col-span-2">Left empty, the draft says “to be completed”. You can change them and create the draft again.</p>
          <button disabled={busy} className="sm:justify-self-start">{contract ? "Update the draft" : "Create contract draft"}</button>
        </form>
        {error && <ErrorNote>{error}</ErrorNote>}
        {contract && (
          <div role="status" className="card flex flex-wrap items-center gap-3 !border-2 !border-accent">
            <div className="mr-auto"><h2>Contract draft created</h2><p className="help">It requires legal review and has not been sent.</p></div>
            <button className="secondary" onClick={() => download(contract, "contract-draft.md")}>Download .md</button>
            <button className="secondary" onClick={() => window.print()}>Print or save as PDF</button>
            <Link href="/" className="cta">Done, back to the dashboard</Link>
          </div>
        )}
      </div>
      {contract && <Document text={contract} />}
    </div>
  );
}

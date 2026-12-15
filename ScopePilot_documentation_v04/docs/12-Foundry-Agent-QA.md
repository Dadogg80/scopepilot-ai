# Foundry agent QA - 2026-12-15

Scope: synthetic ScopePilot V2 discovery to contract, and prompt/response contract review. No customer communication or signature took place. The final guard blocked release of the draft.

| Check | Expected | Result |
| --- | --- | --- |
| Long discovery meeting (`8c66eae6`, `50c1081d`) | A 2,240-word transcript yields a complete Meeting object. | Both runs stopped at 0/8. Foundry invoked Meeting v3 with an agent response, but the wrapper step failed. The first model message was fenced text that did not parse as JSON. The second visible trace payload was not parseable; the trace preview cannot establish a generation limit. |
| Meeting v4, Playground and production (`d5813000`) | The same transcript yields raw strict JSON and retains the material decisions, requirements, exclusions and open questions. | Active v3 had Text and temperature 1 despite its prompt asking for JSON. Restored v2's strict `meeting_intelligence_result` definition, used temperature 0, and kept the v3 revision rules with a compact-output addendum. The candidate returned valid JSON containing the four named integrations and open volume question. Saved and verified v4 active; the production run then completed all eight agent steps. |
| Scope version | Use the agreed v15, not the latest visible version by accident. | v15 was marked Active and was observed in the production control trace. It used JSON Schema and temperature 0. v17 was visible but inactive. No version change was made. |
| Clarification revision (`670325bb` to `06def4d5`) | Keep unchanged scope, replace resolved assumptions, and verify the schedule before generating the offer. | All three questions resolved. The old cost-allocation assumption remained, the estimate fell from 169 to 69 hours, and PostgreSQL, Blob Storage and Resend were no longer named integration tasks. The revised plan assigned 44 hours against 37.5 hours of available capacity and was correctly rejected before Proposal. |
| Customer document (`d5813000`) | The output retains approved product capabilities while excluding actual supplier economics, and it uses the agreed currency. | All eight stages ran, but disclosure validation rejected the offer. The pricing basis was EUR even though the meeting requested NOK. The Proposal v2 prompt also hardcoded an EUR sentence. An isolated NOK prompt candidate gave the right currency and field shape but still copied restricted labels. It was not saved. Approval, acceptance, signature and contract were not reached. |
| Follow-up email | Save a separately editable draft with no sending side effect. | The clarification view copied a generated question email as text; a saved editor, delivery and receipt were not verified. |

## Priorities and acceptance tests

1. Reuse the exact long transcript for Meeting regression tests. Require a complete object, source-backed scope and diagnostics that distinguish malformed responses from timeouts without recording response contents. Keep a per-agent matrix of active version, response schema, temperature and explicit versus inherited token settings. Do not infer token limits from trace display lengths.
2. Compare the full structured scope before and after a volume-only clarification. Keep unaffected requirements and integration work, close the answered question, remove only the superseded assumption, and expose the estimate delta before approval.
3. Separate customer-visible deliverables and exclusions from supplier-only notes at the Public Proposal DTO boundary. A prompt cannot repair DTO clauses that the renderer copies directly. Test a grounded administration capability and an actual supplier amount in the same fixture: preserve the capability, reject the disclosure. Make currency an explicit pricing input; require NOK to remain NOK from input through proposal and contract.
4. Make resource scheduling reject or reallocate overbooked assignments such as 44 hours in a 37.5-hour week before Proposal. Expose the failed constraint in the blocking message.
5. Rerun through approved test offer, version-bound acceptance and a reopened contract, without outbound email. Test the editable email draft and explicit-send behavior separately.

### Public draft recovery (production verified, 15 December 2026)

PR #19 was deployed on Azure and Vercel. The saved synthetic run `d5813000` produced a rebuilt offer without rerunning the agent chain. The internally approved fictional offer produced an unsigned contract (`ed07776d`) that was reopened with the same EUR 22,186.95 total. No signing or sending took place. This does not verify native NOK pricing, customer acceptance automation, Resend sending or the remaining clarification and planning gates.

Project recognised product descriptions into customer wording without editing the internal scope, dropping exclusions, or relaxing the disclosure guard. Scope text carrying supplier amounts or otherwise unrecognised disclosures remains subject to the same blocking rules. When the first draft was blocked only by wording and the saved estimate, pricing and resource plan are available, the owner can rebuild from that public basis without an agent call. The original draft and run remain unchanged. The recovered draft still goes through disclosure and manual approval; a contract can only be built from the approved version. This path uses the saved amount and currency, never a converted or relabelled amount. The calculator now uses the currency declared by the matching rate card, cost base and team data. The configured data still uses EUR; producing a native NOK quote requires a separately configured pricing basis.

## V2 agents not wired to the app

Created and verified in the existing `scopepilot-ai` Foundry project: `setup-agent` v2, `team-resource-agent` v1 and `technical-knowledge-agent` v1. They use the existing `gpt-4.1-mini` deployment, temperature 0 and individual strict JSON response schemas. They have no connected tools, no authoritative writes and no automatic approval. The agent-creation wizard requested new model quota; the supported Foundry API created the last two agents against the existing deployment without provisioning another model. No application wiring was added, and none of the three agents is part of the eight-step runtime test.

## Verification checkpoint — 15 December 2026

| Change | Verified | Still open |
| --- | --- | --- |
| PR #23 and #25 — clarification fidelity | On a targeted synthetic production rerun, the confirmed 500 concurrent users and 250 monthly meetings were reflected consistently; six exclusions were preserved. | That run stopped at the independent capacity guard (92 hours assigned, 75 available). No new price or offer was produced. |
| PR #26 — product entry and workspace split | Production product entry showed no project data; the workspace link opened the protected dashboard. | Unauthenticated access and multi-user isolation are not established by this check. |
| PR #28 and #29 — Setup v5 | Production example preview preserved EUR evidence, required a new NOK rate, and made no write. PR #29 deployed on Vercel and Azure with a pinned, opt-in synthetic smoke test. | Live app-to-Foundry call was not verified; it remains disabled. Approved business rates are not active in the quote flow. |
| PR #30 — project navigation | CI and deployment passed. Local Chromium checks at 320, 390 and 1280 px passed. In production the compact version links and full history opened, and actual replaced runs displayed their historical status. | Separate legacy lineages with the same customer/project name can still appear as separate rail rows. Do not merge their approval records when addressing display grouping. |

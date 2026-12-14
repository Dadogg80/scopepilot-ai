# Proposal revision and implementation handoff

## First release

Open **Discuss changes** on a current proposal. The discussion uses the existing Foundry model deployment, not a separately provisioned agent. It sees only customer-facing scope, exclusions, assumptions and proposal prose, plus the conversation entered in this panel. The backend does not persist the discussion or attach it to approval. The assistant can explain impact and ask a question, but has no tools to update scope, save a proposal, approve it, sign a contract or send anything.

Use **Preview wording changes** for the supported product-name corrections. The owner sees the exact before/after text and selects **Save as new proposal draft** separately. The server recomputes the preview against the same proposal and refuses stale or empty confirmations. It reuses the deterministic Proposal rendering and disclosure validation without another agent call. Price, scope basis, quote date and validity are unchanged. Saved versions require their own approval, and previous approved documents or contracts remain intact.

On an approved, unchanged proposal, **Build checklist from approved proposal** turns the deliverables into implementation checklist items referencing their scope row and version. The checklist is a starting point for review, not a commitment or automatic issue creation. It can be read on screen or exported. Approval is never an instruction to deploy code.

## Next slice: confirmed scope changes

The discussion identifies scope, timeline, price, privacy or commercial terms that need reassessment; it does not add them as direct text changes. The owner reviews them in the scope clarification flow. The next slice should capture a separately confirmed change set with requirement IDs, preserve the original transcript and approved baseline, and give it to Scope & Requirements. It should rerun only affected downstream stages, show changes in scope/time/price, and request new approval. Scope can never be silently reclassified as a wording change to bypass re-estimation.

## Acceptance checks

- Editorial example: correcting a service name does not alter the price, dates or scope; saving requires an explicit preview confirmation.
- Material example: adding automatic delivery is identified as a scope change. No draft is rewritten or email sent.
- Earlier approved proposal bytes remain unchanged after a wording correction produces a subsequent pending draft.
- The implementation checklist is available only for the unchanged approved version.
- Mocked conversation and API tests require no live agents. After owner-approved deployment, verify the current Foundry configuration before a bounded synthetic conversation test; do not send customer content from test fixtures.

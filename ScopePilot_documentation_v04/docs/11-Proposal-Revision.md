# Proposal revision and implementation handoff

## First release

Open **Discuss changes** on a current proposal. The discussion uses the existing Foundry model deployment, not a separately provisioned agent. It sees only customer-facing scope, exclusions, assumptions and proposal prose, plus the conversation entered in this panel. The backend does not persist the discussion or attach it to approval. The assistant can explain impact and ask a question, but has no tools to update scope, save a proposal, approve it, sign a contract or send anything.

Use **Preview wording changes** for the supported product-name corrections. The owner sees the exact before/after text and selects **Save as new proposal draft** separately. The server recomputes the preview against the same proposal and refuses stale or empty confirmations. It reuses the deterministic Proposal rendering and disclosure validation without another agent call. Price, scope basis, quote date and validity are unchanged. Saved versions require their own approval, and previous approved documents or contracts remain intact.

On an approved, unchanged proposal, **Build checklist from approved proposal** turns the deliverables into implementation checklist items referencing their scope row and version. The checklist is a starting point for review, not a commitment or automatic issue creation. It can be read on screen or exported. Approval is never an instruction to deploy code.

## Confirmed scope addition

From an approved offer, use **Add a requirement and re-estimate**. Review the exact functional requirement, assigned ID, and base version. Accepting the preview starts a new, separate run. No discussion message executes changes by itself. Additions only are supported; replacements, deletions and commercial-only changes remain out of scope for this flow.

The run keeps the original transcript and approved document intact. It reuses the saved meeting output from that approved baseline, requires the existing Scope agent to preserve all requirement IDs and texts and include the confirmed addition exactly, and re-estimates against the resulting scope. Missing meeting provenance, a stale base, or missing coverage fails closed. Downstream caching only reuses outputs with matching input fingerprints. Repeating the confirmation cannot start a duplicate run. There is no silent fallback to restart Meeting.

The run compares estimated effort, price and delivery with the approved baseline. Missing figures remain unavailable. The checked proposal includes the confirmed deliverable and requires a new approval. The checklist on that version traces the confirmed deliverable to its requirement ID. No automatic issue creation, deployment, contract signing, or email is performed.

### Recover a draft blocked on wording

If only the proposal wording failed, select **Rebuild draft from saved estimate**. It keeps the original approved prose for unchanged scope, adds the confirmed and sized requirement, uses the saved revised financial and timeline basis, and runs the same disclosure and document validation. It does not reuse any rejected prose, start agents, or bypass a budget/price or quality failure. The old approved offer remains unchanged; the rebuilt draft needs separate approval.

## Acceptance checks

- Editorial example: correcting a service name does not alter the price, dates or scope; saving requires an explicit preview confirmation.
- Material example: adding automatic delivery is identified as a scope change. No draft is rewritten or email sent.
- Earlier approved proposal bytes remain unchanged after a wording correction produces a subsequent pending draft.
- The implementation checklist is available only for the unchanged approved version.
- Mocked conversation and API tests require no live agents. After owner-approved deployment, verify the current Foundry configuration before a bounded synthetic conversation test; do not send customer content from test fixtures.

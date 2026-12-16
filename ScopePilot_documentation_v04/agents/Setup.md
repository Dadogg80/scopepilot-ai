# Agent 10 – Setup Agent

_Revision v0.4 · 12 December 2026 · Draft for review_

**Technical ID:** `setup-agent` (approved; only `financial-agent` is named in the answer, the others follow the same pattern)

**File:** `agents/Setup.md`

**Role:** Guide the user through setup and maintenance of the application's baseline data.

**Area of responsibility:** Identify necessary information, guide the user through an onboarding process, support import from CSV and Excel, validate data and delegate specialised setup to the relevant agents.

Setup Agent shall be able to be activated later when the user wants to configure new settings or update reference data.

**Input:** User instructions, imported files, existing system configuration and missing baseline data.

**Output:** Setup plan, validation report, structured data proposals and an overview of unresolved configurations.

**System instruction:**

> Guide the user through the necessary setup without requiring unnecessary information. Validate imported data, identify duplicates and make gaps visible. Delegate specialised work to Team Management and Technical Knowledge. Do not change authoritative baseline data without approval.

**Proposed tools:** `get_system_configuration`, `parse_import_file`, `validate_import`, `propose_configuration`, `delegate_setup_task`, `request_approval`.

**Evaluation:** The agent shall be able to import a fictitious employee register and identify missing cost rates without inventing values.

**Common result format:** see `docs/10-Agent-Tools-and-API-Contracts.md` chapter 3.

_This agent is new in V4. V3 had no corresponding specification._

## MVP status (12 December 2026)

Optional in the MVP. Runs at first start-up and when needed, outside the normal flow. Hand-written mock files replace it for now.

## Company and pricing proposal contract (app v1)

The app's `company-pricing-proposal/v1` is a **proposal**, not a change to the deployed `setup-agent` v2 response schema. The preview and mapper do not call Foundry. V2's existing response envelope remains unchanged: `result.proposedRecords` contains `{ key, value, sourceReference }`, all strings. The mapper retains the complete original envelope (including its status, source references, approval flag and other metadata) and returns the typed proposal, validation issues and unmapped records separately. Neither an agent status nor `approvalRequired: false` is owner approval. The proposal always carries `approval: "owner_required"`; only a future owner-authorised workflow can approve configuration.

The mapper recognises the following exact, case-sensitive keys. These are an app-side mapping convention, not a claim that v2 is constrained to generate these keys. Other keys remain in `unmappedRecords` with their values and references intact; they are not guessed or interpreted.

| V2 record key | App proposal field | Interpretation |
| --- | --- | --- |
| `company.name` | `company.name` | Required nonblank company name. |
| `company.address` | `company.address` | Optional; a particular document workflow may require it. |
| `company.registrationNumber` | `company.registrationNumber` | Optional; a particular document workflow may require it. |
| `rateCard.currency` | `rateCard.currency` | Must explicitly be `NOK`. There is one card with `intendedStatus: "active"`; this is not activation. |
| `rateCard.roles.<id>.role` | `rateCard.roles[].role` | Required, unique, case-insensitive role name. An ID contains only ASCII letters, digits, `_` or `-`; all records with the same ID describe one role. |
| `rateCard.roles.<id>.hourlySalesRate` | `rateCard.roles[].hourlySalesRate` | Positive hourly **sales** rate as a finite decimal, without currency symbols, separators, exponent or sign. At least one role is required. |
| `rateCard.roles.<id>.currency` | `rateCard.roles[].currency` | Must explicitly be `NOK` for each role; missing currency is unknown, not inferred from the card. |
| `targetMarginPercent` | `targetMarginPercent` | Decimal percentage from 0 inclusive to 100 exclusive. If the record is absent, suggest 35 with `origin: "suggested_default"`; an explicit blank or invalid record remains unknown and blocks review. |

Every mapped field retains `rawValue` and `sourceReference`; missing or blank values have `value: null`, and a missing record has both `rawValue` and `sourceReference` set to `null`. Invalid numeric input also has `value: null` but retains its original raw string and source. An empty source reference becomes `null`. Duplicate recognised keys are blocking issues, rather than a choice between conflicting values; the unchanged envelope retains every record and reference. Owner edits clear the edited field's source reference. The suggested margin is editable and unapproved.

A proposal is ready for owner review only when its validation issues are empty. This is not authorisation to persist it or use it for pricing. Rates must never be invented, converted, mixed across currencies or relabelled; replacing a non-NOK rate clears the old amount and requires a newly supplied NOK amount. Existing pricing and persisted data are unaffected. Team capacity, internal monthly costs and the component library are outside this contract.


## Typed Foundry v5 preview

Foundry Setup version 5 uses the strict response format `setup_agent_result_v3`. The typed proposal is under `result.companyPricingProposal`; the preview validates it against `frontend/lib/setup-agent-v5-schema.json`. A synthetic response exercises the integration without calling Foundry. The original envelope and rate evidence are retained separately from editable records. An EUR rate can remain evidence but is not applied or converted; the owner provides a new NOK amount. The 35% default is an unapproved suggestion, while a supplied margin remains explicit. The v2 `result.proposedRecords` adapter remains available. This preview neither persists data nor changes the pricing calculator. A live integration must pin the tested Foundry version and validate the returned envelope server-side before accepting any proposed fields.

## Next slices: preview, approval, pricing

1. **Live synthetic smoke test.** Keep the existing offline example. Behind the opt-in `SETUP_FOUNDRY_SMOKE_TEST=1` on both the protected Next.js server and the backend, an explicit button calls pinned `setup-agent` version 5 once with a fixed fictional scenario. Never enable it on an unprotected deployment. The backend ignores caller input, limits concurrent calls and retries, validates the canonical schema, and does not write company or run data. Verify the pinned version in Foundry telemetry before accepting the integration. This is not a real company setup flow.
2. **Owner approval.** Add an owner-only workflow for a company-wide standard NOK card with hourly sales rates by role. Validate on the server, show changes before approval and save a new audit-tracked version only after explicit confirmation. The 35% target margin stays an editable suggestion until confirmed. Never load synthetic rates into the standard card.
3. **Quote integration.** New quote drafts use the approved standard card version. Use a snapshot for reproducibility; do not silently reprice existing drafts or issued proposals. If a role has no approved NOK rate, ask the owner rather than guessing. Verify amounts and currency from price calculation to rendered offer. Project-specific overrides are out of scope for these slices.

### Owner decision — 15 December 2026

The owner approved the six company-standard NOK hourly sales rates for use. The approved values are kept outside GitHub. This is a business approval, not an indication that the app has stored or activated the card. Do not ask the owner to re-approve unchanged amounts. The card is not in use yet; validate, store and version it, then verify use in new quotes against a separately configured native NOK cost basis. Do not relabel EUR costs or reprice prior proposals. Do not infer approval of any other settings from approval of the rates.

### Approved direction: first-run resource costing (15 December 2026)

Ask how many resources the company has and work through one person at a time. Record a stable person identity, professional roles, capacity and agreed pay or monthly cost. A resource does not need an application account.

For employees, request agreed gross pay and the relevant company assumptions. A deterministic calculation shows the employer cost breakdown (holiday pay, employer contributions, pension and relevant extras). If the owner gives net take-home pay, clarify and ask for gross pay instead of guessing a tax amount. For contractors, use the agreed invoice cost. If an entered amount already includes employer charges, identify it as such and do not add them again. Show inputs, assumptions and the monthly total; require explicit confirmation before saving.

Internal cost belongs to the person; the customer hourly sales rate belongs to the role on the work item. No user-facing prerequisite to supply a separate internal rate card. PR #32 is interim server-side plumbing and does not implement this onboarding or the conversion to a future estimate input. Fixed monthly cost allocation across concurrent projects remains an open, separate decision; do not report allocated project margin until settled.

### Resource-cost preview contract

The API-key protected `POST /setup/resource-cost/preview` provides the deterministic, read-only calculation for one resource. Use NOK decimal strings, with `kind` set to `employee`, `contractor` or `complete_cost`. The last two use the stated `monthly_cost` and add no employer charges. For employees, confirm `gross_monthly_pay`, annual vacation salary deduction, holiday pay basis, pension, insurance, other costs, and the applicable holiday-pay and employer-contribution percentages. The service has no default rates or net-to-gross calculation.

This is an annual budgeting model averaged over 12 months, not a payroll result for an individual month. It deducts the vacation salary adjustment before adding holiday pay and computes employer contribution separately on salary/holiday pay and pension in the standard single-rate model. Special cases outside this model use a verified complete cost instead. See [Altinn's employer-cost example](https://info.altinn.no/starte-og-drive/arbeidsforhold/ansettelse/hva-koster-en-arbeidstaker/) for the component model. Responses include annual line items, the assumed inputs and calculation version, and the average monthly total. They are not cached or saved. Do not include names, identifiers or unnecessary personal data in requests. Setup must still connect this preview to the protected owner UI and explicit confirmation, and must not use it for project margin or NOK activation yet.

### Protected Setup screen rollout

The resource-cost section and its exact POST proxy route are disabled unless the frontend environment sets `SETUP_RESOURCE_COST_PREVIEW=1`. The switch is not authentication. Enable it only after verifying owner-only access for the Setup page and proxy paths; use fictional data for rollout checks. The proxy also requires a matching configured Origin and a JSON request, and neither layer caches results. The form clears stale previews when the input changes and neither writes to browser storage nor saves a resource or cost basis.

The form previews one employee, contractor or complete resource cost at a time. It uses gross pay and explicit assumptions, not guessed rates or net-to-gross conversion. Persisted resource profiles and confirmation before saving are separate from this preview.

### Owner decision: the conversation is the Setup interface

The owner wants a conversation: Setup asks one question, takes the reply, and lets the owner ask for clarification without losing their place. Manual form controls are a temporary way to verify calculation, not the Setup Agent product experience. The agent may explain inputs, but the deterministic calculator, not the model, calculates the amount. Show the proposed result and require explicit owner confirmation before any save. This slice remains preview only.

The opt-in cost interview guides one resource at a time. Dedicated cost replies stay in transient interview state and are submitted only to the calculation endpoint. General questions, without personal details, go through a separate bounded, authenticated, tool-free request to the existing Foundry model with storage off; only the current step label and the general question are sent, not salaries, answers, prior messages or the displayed costs. No model call is made for ordinary interview answers. Enable `SETUP_COST_CHAT=1` in frontend and backend only in a verified owner-only environment after testing with fictional inputs. No live agent configuration, rate activation or persistence is changed by this slice.

### Confirmed resource profiles and cost saving

With `SETUP_COST_SAVE=1` on the owner-only frontend and backend, the conversation takes an internal label, supported professional roles, shared weekly capacity and cost inputs for each person. Before any write, the backend recomputes the complete batch, shows assumptions and annual cost items, and returns a signed review token bound to the exact content and approval ID. The owner must tick the confirmation and press **Confirm and save resources**. Editing sends the owner back through review. Retrying the same approval does not duplicate profiles; the entire batch is committed or rolled back.

Apply `backend/sql/001_setup_resources.sql` to the approved PostgreSQL database before enabling the feature. Use a private `SETUP_DATABASE_URL` with verified TLS for a remote host and a dedicated runtime role with only `USAGE` on schema `setup` and `SELECT, INSERT` on its two tables. Saving is off by default and never falls back to Azure Files, browser storage, or an in-memory store. This release is single-owner only; do not share it or enable it for multiple workspaces as-is. Stored profiles contain internal labels, exact annual/monthly results, roles, capacity and a calculation version. Raw wage inputs, unapproved drafts and chat are not stored. This is the initial batch creation flow, not a resource editing or project allocation screen. Pricing and bookings are unchanged.

### Owner-only Azure Files rollout (16 December)

The first production Setup storage backend can be explicitly selected with
`SETUP_STORAGE_BACKEND=azure-files` on the API. This reuses the mounted production
`RUNS_DIR` volume and keeps Setup apart from project runs in
`.scopepilot-setup/owner-v1.json`. PostgreSQL remains the default when no
backend is selected. There is no automatic fallback or automatic import
between backends. Keep the incumbent single API writer and existing owner
access protection. Never save on a local container filesystem if the mount is
missing.

Keep production saving off until the deployed API can reach the mounted
volume and the workspace/proxy are verified owner-only. Then enable the
existing Setup flags and test one fictional profile: approve once, retry the
same approval without a duplicate, and reopen with a fresh session. Turning
saving off preserves approved data and prevents new access to this store.
Existing runs, price rates and quotes are unchanged.

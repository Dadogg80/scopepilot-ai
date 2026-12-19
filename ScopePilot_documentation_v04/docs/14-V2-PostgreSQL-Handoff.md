# V2 PostgreSQL handoff

**Date:** 15 December 2026. **Scope:** owner-only Setup persistence, the first V2 PostgreSQL slice. This is an operations handoff, not authorisation to activate production writes or migrate data.

## What is in production

- [PR #37](https://github.com/Dadogg80/scopepilot-ai/pull/37) merged and its exact commit was verified on Azure and Vercel. The Setup chat can generate a signed review and explicitly approve a save; production saving is **off**. Preview is not persistence.
- The PR included 399 backend tests (with a local ephemeral PostgreSQL instance), 234 frontend tests and TypeScript. The local synthetic path from frontend through backend to PostgreSQL saved an approved profile exactly once. These checks do not verify live database connectivity or production saving.
- No PostgreSQL migration was run against Azure. There is no new runtime database credential, network path, production write, or change to the active deployment. Existing runs stay where they are; no historical migration is planned.

## Provisioning evidence

- Norway East is restricted for this subscription. Sweden Central rejected the small burstable size in the default and alternate zone, and also rejected the next size with a regional capacity error. West Europe and Germany West Central reported subscription restrictions before provisioning.
- The owner approved checking alternative EU regions sequentially, stopping at the first verified server. Retain the small supported burstable size, 32 GiB storage, local backups, Entra administration with the owner as sole administrator, password authentication disabled and public network access disabled. This is not approval for a new runtime environment, networking spend, production cutover or data migration.
- **Azure result:** Azure reports one B1ms server in North Europe (Ireland) as Ready with 32 GiB, Entra authentication enabled, and public access and password authentication disabled. The management-plane status is not an application connectivity test. The administrator list contained exactly one entry, matching the owner. The parent Azure deployment was still finalising at the last check; no other regions were attempted after verifying the resource. Private DNS and an application SQL connection have not yet been tested.

## Next action and release gate

1. Confirm the private network design and cost before provisioning. The existing Container Apps environment uses Azure's default networking; it cannot reach a private PostgreSQL endpoint as configured. Plan a VNet-backed runtime environment with separate app and private endpoint subnets, Private Endpoint and linked DNS. Test with synthetic data only. Do not open the database to all Azure services or add an allowlist of changing public egress addresses.
2. Prefer workload identity with a fresh Microsoft Entra token per connection and a distinct least-privilege application role. Use a separate migration identity to run [the Setup migration](../../backend/sql/001_setup_resources.sql); grant the runtime only schema usage and the required select/insert permissions. Verify TLS, DNS, authentication and denied unauthorised access.
3. In an isolated owner-only environment, prove review → explicit approval → save → reopen using a fictional resource. Confirm persistence across restart, replay safety, no new record on rejected or unauthorised requests, and no retained chat/payroll payload. Production save stays off until this gate passes.
4. If replacing the production runtime later, drain and stop the old writer before starting the new one against the existing Azure Files share. Preserve the rollback path without allowing concurrent writers. This slice does not enable NOK sales pricing or implement PostgreSQL for new project/run data.

Related: [Azure deployment runbook](08-Azure-CICD-Runbook.md), [V2 roadmap](13-V2-Roadmap-and-Product-Experience.md), [Setup contract](../agents/Setup.md), [Azure Container Apps networking](https://learn.microsoft.com/en-us/azure/container-apps/networking), [Private Endpoint overview](https://learn.microsoft.com/en-us/azure/private-link/private-endpoint-overview/).

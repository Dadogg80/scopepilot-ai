# Azure backend CI/CD runbook

## Deployment checkpoint — 14 December 2026

The owner reported a successful manual production deployment from commit
`cb4bd838b16c753eed9b15c4c131e3169a4bd2c6`, with image digest
`sha256:192ebd0f97b35b770c122de1bc286520f737786df329c5b986764ffe2c0be700`.
Revision `ca-scopepilot-api--git-cb4bd838b16c` returned HTTP 200 from `/health`,
was Healthy and Provisioned, and received 100% of traffic with one replica.
All preceding revisions were inactive with zero replicas. The owner also
confirmed that existing project records were visible in the application.
The record manifest was not compared for this deployment. A subsequent owner
functional check showed zero open clarifications after submitting both answers,
and all eight processing steps completed. Proposal validation still blocked
functional financial wording, and a stale assumption remained visible. Full
functional acceptance remains pending. The UI diagnostics status was unknown,
independently of the successful liveness check. Do not treat these observations
as proof of complete record integrity or production readiness.

The observed cutover used the ACA whole-app stop operation, confirmed zero
replicas, deactivated the old revision, updated the image while the app remained
Stopped, checked that only the replacement was active, then started the app.
This is the observed single-writer procedure for the existing MVP, not a
cross-client filesystem locking guarantee.

## Workflow design

`Verify ScopePilot` retains its backend and frontend jobs. The deployment job
runs only after both succeed, on main pushes or main manual dispatches in the
owner's repository, and only when the repository variable `AZURE_DEPLOY_ENABLED`
is exactly `true`. Pull requests do not get Azure credentials. Production jobs
are serialized without cancelling an in-progress rollout. A stale commit is
rejected before build and again before cutover. The runner builds Linux/AMD64,
pushes a unique commit/run/attempt tag, and deploys the registry digest. No ACR
Tasks, permanent Azure client secret, registry admin account or local Mac is
required. Vercel remains independently managed.

The workflow checks the existing 0–1 replica limit, mounted Azure Files volume,
`nobrl`, `RUNS_DIR`, system-assigned identity, revision mode and current traffic.
The previous digest must be available for rollback. The script waits for zero
replicas before stopping the app and checks every revision again before starting.
It does not change storage, environment settings, Foundry models or approvals.
A failed startup or health check attempts a controlled rollback to the previous
image, using a new revision and the same stop-before-start checks. An ambiguous
update or failed rollback attempts to stop the app and requires owner inspection.
The workflow fails even when rollback succeeds; it must not report the failed
release as successful. Rollback restores code, not production data.

**Important limitation:** zero replicas is an idle signal, not an application-level
drain or lock. The owner must not start new work during a release. Automatic
rollout is suitable only for the existing single-user MVP with that operating
rule. Do not deploy during active processing or concurrently with a manual Azure
rollout. A cancelled runner or an Azure operation with an uncertain outcome can
require manual recovery; no automatic recovery is guaranteed. The `/health`
check verifies liveness, not agent behavior, record integrity or full readiness.

## One-time activation (owner action)

Keep `AZURE_DEPLOY_ENABLED` unset or `false` until all steps are ready.

1. In GitHub Settings → Environments, create `azure-production` and restrict
   deployment branches to `main` only (no tags). Review repository visibility,
   environment restrictions, branch protection and workflow-change review before
   enabling. If the required environment restrictions are unavailable on the plan,
   do not enable this workflow as written. A required reviewer can be used for the
   first live verification and removed only after owner acceptance.
2. Use an approved dedicated Entra application/service principal or user-assigned
   identity for GitHub deployment; do not reuse the runtime identity. Creating an
   identity or changing roles requires owner authorization. Configure a federated
   credential for issuer `https://token.actions.githubusercontent.com`, audience
   `api://AzureADTokenExchange`, and the actual GitHub OIDC subject for this repo
   and the `azure-production` environment. With the traditional subject format it
   is `repo:Dadogg80/scopepilot-ai:environment:azure-production`; verify whether
   the repository uses an immutable-ID or customized subject before configuring
   trust. Do not create a client secret.
3. Grant only the permissions required for the existing Container App, revision
   operations and registry. Start with Container Apps Contributor scoped to
   `ca-scopepilot-api`, plus necessary read-only access to the existing environment
   if the CLI requires it. For ACR, inspect its role-assignment mode: use AcrPush
   for registry RBAC, or Container Registry Repository Writer with a condition
   restricting access to `scopepilot-api` for ABAC mode, plus necessary registry
   metadata read permission. Test the exact permissions; do not grant subscription
   Contributor, Owner, registry admin, key-listing or unrelated data access as a
   workaround. Preserve the existing runtime identity and image-pull permission.
4. Under the `azure-production` environment's variables, set `AZURE_CLIENT_ID`,
   `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID` using the approved identity and
   existing subscription. These are identifiers, not credentials. Never commit
   their values or copy access tokens into GitHub logs or this repository.
5. Merge only after the PR test jobs pass and the owner reviews the workflow and
   script. Verify the current production configuration and idle state. Set the
   repository Actions variable `AZURE_DEPLOY_ENABLED=true` and manually dispatch
   `Verify ScopePilot` on main during an agreed idle maintenance window. Verify
   OIDC, permissions, registry digest, revision transitions, health and existing
   project access. If any check fails, disable the variable and investigate before
   enabling automatic deployment. Future main pushes then trigger deployment.

Do not cancel an active deployment to disable subsequent ones. Disable the
variable first, then inspect the active run. If recovery is required, use the
Azure portal or CLI to inspect whole-app running status and revision state. Stop
and confirm zero replicas before activating or creating any replacement. Preserve
old image digests and revisions; never start two writers or delete run data.

References:
- https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect
- https://docs.github.com/en/actions/reference/security/oidc
- https://learn.microsoft.com/en-us/azure/container-registry/container-registry-roles
- https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/container-apps/stop?view=rest-resource-manager-containerapps-2025-07-01
- https://learn.microsoft.com/en-us/rest/api/resource-manager/containerapps/container-apps/start?view=rest-resource-manager-containerapps-2025-07-01

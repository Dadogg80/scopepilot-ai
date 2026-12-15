# V2 private PostgreSQL rollout

**Status:** implementation and isolated verification in progress. The production app still uses its current network and does not write to PostgreSQL. This rollout covers approved Setup profiles only, not project or run migration.

## Status of validation

- Azure What-if rejected a second Container Apps environment in Norway East (regional limit), and rejected a second environment in North Europe (subscription-wide limit). No existing environment was changed or stopped. Azure What-if accepted the alternative App Service plan in Norway East with create-only operations. The real deployment was rejected: Linux B1 is not allowed on this subscription in Norway East. Azure created the network, DNS and Private Endpoint, but no App Service plan or app. The network was confirmed isolated and unused, and rollback removed the endpoint, DNS resources and isolated network. The post-rollback inventory confirmed no test resources remained. Production, the Ireland database and its public-access restriction are unchanged.
- Bicep compilation passed. The backend passed 409 tests with disposable PostgreSQL 17 running locally, including Setup approval, retries, replay conflict rollback and read-back. The managed identity token and TLS arguments were tested with fakes; private Azure DNS, identity login and production persistence remain unverified. The isolated [probe app template](../../infra/azure/setup-app-service-probe.bicep) compiles, and the [DNS/TLS probe](../../infra/azure/probe_postgres_tls.py) passes Python syntax checks. They have not yet been deployed or run against Azure.

## Sequence

1. Validate [the network template](../../infra/azure/setup-private-network.bicep) against the intended subscription and resource group. Use incremental mode, unused names and non-overlapping CIDRs. It creates a new Consumption environment (or, only when approved, a Linux B1 App Service plan), a runtime subnet, a separate endpoint subnet, a PostgreSQL Private Endpoint and linked private DNS. It does not deploy an app, expose PostgreSQL publicly or change the old environment. Keep budget review separate from live approval.
2. Deploy an isolated API into the new host (connect the App Service app to the delegated runtime subnet if selected) without mounting the existing runs volume and without production traffic or data. Check that the ordinary PostgreSQL FQDN resolves to the private endpoint and PostgreSQL accepts a TLS connection with hostname and CA verification. Prefer a managed identity created for that runtime, rather than the owner account or a database password. No broad Azure firewall exception.
3. From an approved operator session on the private network, use an Entra administrator to apply [the Setup migration](../../backend/sql/001_setup_resources.sql). Create the login role bound to the application's Entra object ID using Azure PostgreSQL's Entra role function and grant only database connection, schema usage and select/insert on the two Setup tables. Verify the role cannot create, alter, update or delete Setup records. Do not make the app an Entra administrator and do not print or store OAuth tokens.
4. On that isolated API enable `SETUP_COST_SAVE=1` and `SETUP_DATABASE_AUTH=managed-identity`; supply `SETUP_DATABASE_HOST`, `SETUP_DATABASE_NAME` and `SETUP_DATABASE_USER` to the backend. Do not configure `SETUP_DATABASE_URL` in this mode. The backend uses its system-assigned identity and acquires a current token per new SQL connection; verified TLS and the default system CA trust bundle are required. Existing local DSN configuration remains supported.
5. Run a synthetic Setup review, approval, retry, resource read and access-denied test on the isolated deployment. Reopen after restarting the API and confirm the same single row exists. Keep Vercel production unchanged until those checks pass.
6. At cutover, preserve owner-only Vercel protection and authentication for the backend. Stop and verify the old writer is down before attaching the shared runs volume to the replacement. Test the new backend, switch the production proxy, then verify Setup approve → save → reopen via the real owner entry point. If validation fails, turn saving off, stop the new writer and restore the old deployment and proxy. Never run both writers simultaneously. Do not merge GitHub deployment changes that still target the wrong environment after migration.

## Handoff for the next operator

- The rollback inventory was verified. Do not retry B1 in Norway East on the same subscription. Before attempting a different region or SKU, confirm its availability and budget, and agree the deployment scope. Once an isolated runtime is available, verify the approved Private Endpoint, matching DNS record and VNet link before deploying the probe.
- The probe app denies public app ingress, disables SCM/FTP basic authentication, has no credential or workload data and does not mount any volumes. Use an authorised Entra operator session for diagnostics. Only after DNS plus verified TLS succeed attempt a separate synthetic SQL smoke test.
- Keep the bounded experiment within the approved trial period, with the billing spending limit intact and no Marketplace purchases. Never remove, upgrade or migrate the existing production environment to work around a quota.
- This branch is an isolated validation handoff. Merging to main is not required for the staging checks; hold any production rollout until the results below are verified.

## Evidence required before production activation

- Azure template validation and an isolated resource/connection test; local syntax or unit tests alone are not Azure validation.
- The authenticated owner can approve a fictional resource and reopen it after restart. Unapproved changes, repeated approval and requests without authorisation create no new records.
- Existing projects remain accessible. No production secrets, recordings, customer data or existing runs were imported to the isolated validation environment.
- The database can stay private in its existing region. A resource state of Ready does not establish network reachability.

Related: [PostgreSQL private endpoint](https://learn.microsoft.com/en-us/azure/postgresql/network/how-to-networking-servers-deployed-public-access-add-private-endpoint), [Container Apps network setup](https://learn.microsoft.com/azure/container-apps/networking), [PR #38 PostgreSQL handoff](https://github.com/Dadogg80/scopepilot-ai/pull/38).

## Flex Consumption fallback checkpoint

- North Europe also rejected Linux B1: the trial subscription had zero B1 quota. The plan-only attempt left no resources. An empty FC1 plan in Norway East was accepted, and the current production backend still answers separately. A staged function can exercise private DNS and TLS without a production route, database login or data.
- The [Flex test template](../../infra/azure/setup-flex-probe.bicep) uses the existing FC1 plan, an isolated test storage account, managed identity and anonymous access disabled. It does not use the existing Azure Files share or production credentials. The [probe code](../../infra/azure/flex_probe/) has no HTTP route and only emits a synthetic connection status. Stop the test app after evidence is collected. Approval and storage behavior in the real app are still separate gates.

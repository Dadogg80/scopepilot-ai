"""Owner-only working sets of approved Setup resource costs, persisted in PostgreSQL.

Only approved results and profile labels are persisted, never wage inputs or chat.
"""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
import hashlib
import hmac
import json
import re
import ssl
from uuid import UUID

from .config import setting
from .resource_costs import ResourceCostInputError, preview_resource_cost

ROLES = {"senior", "mid", "junior", "designer", "tester", "pm"}
WORKSPACE = "scopepilot-owner-v2"
MAX_RESOURCES = 20
POSTGRES_TOKEN_SCOPE = "https://ossrdbms-aad.database.windows.net/.default"


class ResourceSetupInvalid(ValueError):
    pass


class ResourceSetupUnavailable(RuntimeError):
    pass


class ResourceSetupConflict(RuntimeError):
    pass


def _uuid(value: object) -> str:
    if not isinstance(value, str):
        raise ResourceSetupInvalid("Expected a resource or approval identifier.")
    try:
        uid = UUID(value)
    except ValueError:
        raise ResourceSetupInvalid("Expected a resource or approval identifier.") from None
    if uid.version != 4 or str(uid) != value:
        raise ResourceSetupInvalid("Expected a canonical resource or approval identifier.")
    return value


def prepare_batch(payload: object, signing_key: str) -> dict:
    if not isinstance(payload, dict) or set(payload) != {"approval_id", "resources"}:
        raise ResourceSetupInvalid("Provide a single Setup batch.")
    batch_id = _uuid(payload["approval_id"])
    rows = payload["resources"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_RESOURCES:
        raise ResourceSetupInvalid("Review between one and twenty resources.")
    seen: set[str] = set()
    resources, recipes = [], []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "label", "roles", "weekly_hours", "cost"}:
            raise ResourceSetupInvalid("Each resource needs a label, roles, weekly hours, and cost.")
        uid = _uuid(row["id"])
        label = row["label"]
        roles = row["roles"]
        hours = row["weekly_hours"]
        if (uid in seen or not isinstance(label, str) or not 1 <= len(label.strip()) <= 64
                or not label.strip().isprintable()):
            raise ResourceSetupInvalid("Each resource needs a unique identifier and a valid internal label.")
        if (not isinstance(roles, list) or not roles or not all(isinstance(role, str) and role in ROLES for role in roles)
                or len(roles) != len(set(roles))):
            raise ResourceSetupInvalid("Choose one or more distinct supported roles for each resource.")
        if (not isinstance(hours, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,2})?", hours)
                or not Decimal(0) < Decimal(hours) <= Decimal(168)):
            raise ResourceSetupInvalid("Enter weekly capacity above zero and at most 168 hours.")
        try:
            calc = preview_resource_cost(row["cost"])
        except ResourceCostInputError as error:
            raise ResourceSetupInvalid(str(error)) from None
        seen.add(uid)
        resources.append({
            "id": uid, "label": label.strip(), "roles": sorted(roles),
            "weekly_hours": format(Decimal(hours), ".2f"),
            "kind": calc["kind"], "currency": "NOK", "calculation_version": calc["calculation_version"],
            "annual_cost": calc["annual_cost"], "average_monthly_cost": calc["average_monthly_cost"],
        })
        recipes.append({"assumptions": calc["assumptions"], "annual_components": calc["annual_components"]})
    packed = json.dumps([WORKSPACE, batch_id, resources, recipes], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    token = hmac.new(signing_key.encode(), packed.encode(), hashlib.sha256).hexdigest()
    return {"approval_id": batch_id, "resources": resources, "details": recipes, "review_token": token, "saved": False}


@lru_cache(maxsize=1)
def _managed_identity():
    from azure.identity import ManagedIdentityCredential

    return ManagedIdentityCredential(connection_timeout=3, read_timeout=3, retry_total=0)


def _managed_identity_connect():
    import psycopg
    from azure.core.exceptions import AzureError

    # Use the server's Azure hostname for certificate validation. Private DNS
    # resolves this hostname inside the app's network; never connect by IP.
    host = setting("SETUP_DATABASE_HOST")
    database = setting("SETUP_DATABASE_NAME")
    user = setting("SETUP_DATABASE_USER")
    role_or_db = r"[a-z_][a-z0-9_]{0,62}"
    if (not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.postgres\.database\.azure\.com", host)
            or not re.fullmatch(role_or_db, database) or not re.fullmatch(role_or_db, user)):
        raise ResourceSetupUnavailable("The managed Setup database is not configured.")
    ca_file = ssl.get_default_verify_paths().cafile
    if not ca_file:
        raise ResourceSetupUnavailable("The system TLS certificate store is unavailable.")
    try:
        token = _managed_identity().get_token(POSTGRES_TOKEN_SCOPE).token
    except AzureError:
        # Do not include identity-service response details or credentials in the API.
        raise ResourceSetupUnavailable("The Setup database identity is unavailable.") from None
    if not token:
        raise ResourceSetupUnavailable("The Setup database identity is unavailable.")
    return psycopg.connect(
        host=host, port=5432, dbname=database, user=user, password=token,
        sslmode="verify-full", sslrootcert=ca_file, connect_timeout=5,
        options="-c statement_timeout=8000",
    )


def _connect():
    if setting("SETUP_COST_SAVE") != "1":
        raise ResourceSetupUnavailable("Cost saving is not enabled.")
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    try:
        auth = setting("SETUP_DATABASE_AUTH", "dsn")
        dsn = setting("SETUP_DATABASE_URL")
        if auth == "managed-identity":
            if dsn:
                raise ResourceSetupUnavailable("Configure only one Setup database authentication mode.")
            return _managed_identity_connect()
        if auth != "dsn" or not dsn:
            raise ResourceSetupUnavailable("The Setup database is not configured.")
        params = conninfo_to_dict(dsn)
        host = params.get("host")
        if not host or params.get("hostaddr") or params.get("service") or "," in host:
            raise ResourceSetupUnavailable("Configure a single explicit Setup database host.")
        if host not in ("localhost", "127.0.0.1", "::1") and not host.startswith("/") and params.get("sslmode") != "verify-full":
            raise ResourceSetupUnavailable("The remote Setup database must verify TLS certificates.")
        return psycopg.connect(dsn, connect_timeout=5, options="-c statement_timeout=8000")
    except psycopg.Error:
        raise ResourceSetupUnavailable("The Setup database is unavailable.") from None


def save_batch(payload: object, signing_key: str) -> dict:
    if not isinstance(payload, dict) or set(payload) != {"draft", "review_token", "confirmed"} or payload["confirmed"] is not True:
        raise ResourceSetupInvalid("Confirm the reviewed batch before saving.")
    token = payload["review_token"]
    prepared = prepare_batch(payload["draft"], signing_key)
    if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{64}", token) or not hmac.compare_digest(token, prepared["review_token"]):
        raise ResourceSetupConflict("The draft has changed. Review it again before saving.")
    import psycopg
    from psycopg.types.json import Jsonb
    batch_id, rows = prepared["approval_id"], prepared["resources"]
    try:
        with _connect() as conn:
            res = conn.execute(
                """INSERT INTO setup.approvals (workspace_id, id, receipt)
                   VALUES (%s, %s, %s) ON CONFLICT (workspace_id, id) DO NOTHING RETURNING id""",
                (WORKSPACE, batch_id, token),
            ).fetchone()
            if res is None:
                existing = conn.execute("SELECT receipt FROM setup.approvals WHERE workspace_id = %s AND id = %s",
                                        (WORKSPACE, batch_id)).fetchone()
                if not existing or not hmac.compare_digest(existing[0], token):
                    raise ResourceSetupConflict("This approval already belongs to another reviewed batch.")
                return {"approval_id": batch_id, "saved": True, "count": len(rows)}
            for row in rows:
                conn.execute("""INSERT INTO setup.resource_costs (workspace_id, id, approval_id, profile)
                                VALUES (%s, %s, %s, %s)""", (WORKSPACE, row["id"], batch_id, Jsonb(row)))
        return {"approval_id": batch_id, "saved": True, "count": len(rows)}
    except psycopg.errors.UniqueViolation:
        raise ResourceSetupConflict("A resource is already saved. Review the current records.") from None
    except psycopg.Error:
        raise ResourceSetupUnavailable("The Setup database could not save this batch. No partial batch was written.") from None


def saved_resources() -> dict:
    import psycopg
    try:
        with _connect() as conn:
            rows = conn.execute(
                """SELECT r.profile FROM setup.resource_costs r JOIN setup.approvals a
                   ON a.workspace_id=r.workspace_id AND a.id=r.approval_id
                   WHERE r.workspace_id=%s ORDER BY a.approved_at DESC,r.id LIMIT 200""",
                (WORKSPACE,),
            ).fetchall()
        return {"resources": [r[0] for r in rows]}
    except psycopg.Error:
        raise ResourceSetupUnavailable("The Setup database is unavailable.") from None

"""Exercise the real Setup store against the disposable Azure setup_test database."""

from argparse import ArgumentParser
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from uuid import UUID

from scopepilot import setup_resource_store as store


def require(condition, check):
    if not condition:
        raise RuntimeError(check)


def verify_role():
    with store._connect() as conn:
        row = conn.execute(
            """
            SELECT current_database(), current_user, rolsuper, rolcreaterole, rolcreatedb,
                   has_schema_privilege('setup','USAGE'), has_schema_privilege('setup','CREATE'),
                   has_database_privilege(current_database(),'CREATE')
            FROM pg_roles WHERE rolname = current_user
            """
        ).fetchone()
        require(
            row == ("setup_test", "setup_stage_runtime", False, False, False, True, False, False),
            "unexpected_role_or_database",
        )
        for table in ("setup.approvals", "setup.resource_costs"):
            allowed = conn.execute(
                """
                SELECT array_agg(has_table_privilege(%s, privilege) ORDER BY ordinal)
                FROM unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','TRIGGER','REFERENCES'])
                WITH ORDINALITY AS permissions(privilege, ordinal)
                """,
                (table,),
            ).fetchone()[0]
            require(allowed == [True, True, False, False, False, False, False], "unexpected_table_grants")


def scenario(phase, fixture):
    verify_role()
    resource_id = str(UUID(bytes=sha256(fixture.bytes + b"resource").digest()[:16], version=4))
    # The key derives only from the isolated test fixture and is not a deployment secret.
    key = sha256(fixture.bytes + b"synthetic-approval").hexdigest()
    draft = {
        "approval_id": str(fixture),
        "resources": [{
            "id": resource_id, "label": "Synthetic persistence check", "roles": ["tester"],
            "weekly_hours": "4",
            "cost": {"kind": "contractor", "currency": "NOK", "monthly_cost": "321.09"},
        }],
    }
    review = store.prepare_batch(draft, key)
    if phase == "save":
        packet = {"draft": draft, "review_token": review["review_token"], "confirmed": True}
        rejected = 0
        try:
            store.save_batch(dict(packet, confirmed=False), key)
        except store.ResourceSetupInvalid:
            rejected += 1
        changed = deepcopy(draft)
        changed["resources"][0]["label"] = "Changed after review"
        try:
            store.save_batch(dict(packet, draft=changed), key)
        except store.ResourceSetupConflict:
            rejected += 1
        require(rejected == 2, "invalid_review_not_rejected")
        expected = {"approval_id": str(fixture), "saved": True, "count": 1}
        require(store.save_batch(packet, key) == expected, "save_failed")
        require(store.save_batch(packet, key) == expected, "retry_failed")
    # Each invocation opens its own independent connections. The caller starts
    # a fresh process for 'reopen' after the 'save' invocation has exited.
    with store._connect() as conn:
        approvals, profiles = conn.execute(
            """
            SELECT (SELECT count(*) FROM setup.approvals WHERE workspace_id=%s AND id=%s),
                   (SELECT count(*) FROM setup.resource_costs WHERE workspace_id=%s AND approval_id=%s)
            """,
            (store.WORKSPACE, fixture, store.WORKSPACE, fixture),
        ).fetchone()
    require((approvals, profiles) == (1, 1), "wrong_fixture_row_count")
    matching = [r for r in store.saved_resources()["resources"] if r["id"] == resource_id]
    require(matching == review["resources"], "reopened_resource_mismatch")
    require(matching[0]["annual_cost"] == "3853.08", "wrong_annual_cost")
    return {"ok": True, "phase": phase, "approval_count": approvals, "resource_count": profiles}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("save", "reopen"))
    parser.add_argument("fixture", type=UUID, help="Use the same randomly generated UUIDv4 for both processes")
    args = parser.parse_args()
    try:
        require(args.fixture.version == 4, "fixture_must_be_uuid4")
        require(
            os.environ.get("SCOPEPILOT_SYNTHETIC_SQL") == "1"
            and os.environ.get("SETUP_COST_SAVE") == "1"
            and os.environ.get("SETUP_DATABASE_NAME") == "setup_test"
            and os.environ.get("SETUP_DATABASE_USER") == "setup_stage_runtime"
            and os.environ.get("SETUP_DATABASE_AUTH") == "managed-identity"
            and not os.environ.get("SETUP_DATABASE_URL"),
            "staging_only",
        )
        result = scenario(args.phase, args.fixture)
    except Exception as exc:
        # Never print a database exception, connection string, token or profile.
        result = {"ok": False, "phase": args.phase, "error_type": type(exc).__name__}
    print(json.dumps(dict(result, checked_at=datetime.now(timezone.utc).isoformat())))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

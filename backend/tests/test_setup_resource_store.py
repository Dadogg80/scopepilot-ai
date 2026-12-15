from copy import deepcopy
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from scopepilot import api, setup_resource_store as store

ROOT = Path(__file__).resolve().parents[2]


def draft():
    return {"approval_id": str(uuid4()), "resources": [{
        "id": str(uuid4()), "label": "Synthetic tester", "roles": ["tester", "mid"], "weekly_hours": "40",
        "cost": {"kind": "contractor", "currency": "NOK", "monthly_cost": "321.09"},
    }]}


def test_review_recalculates_and_excludes_raw_costs_from_the_profile():
    original = draft()
    reviewed = store.prepare_batch(original, "test-key")
    assert not reviewed["saved"]
    assert reviewed["resources"][0]["annual_cost"] == "3853.08"
    assert reviewed["resources"][0]["weekly_hours"] == "40.00"
    assert "cost" not in reviewed["resources"][0]
    assert reviewed["details"][0]["assumptions"] == {"monthly_cost": "321.09"}
    edited = deepcopy(original)
    edited["resources"][0]["cost"]["monthly_cost"] = "322"
    assert reviewed["review_token"] != store.prepare_batch(edited, "test-key")["review_token"]


def test_review_requires_all_profile_inputs_and_cannot_be_reused_after_changes(monkeypatch):
    original = draft()
    token = store.prepare_batch(original, "test-key")["review_token"]
    original["resources"][0]["label"] = "Changed"
    monkeypatch.setattr(store, "_connect", lambda: pytest.fail("invalid approval attempted storage"))
    with pytest.raises(store.ResourceSetupInvalid):
        store.save_batch({"draft": original, "review_token": token, "confirmed": False}, "test-key")
    with pytest.raises(store.ResourceSetupConflict):
        store.save_batch({"draft": original, "review_token": token, "confirmed": True}, "test-key")
    original["resources"][0]["roles"] = ["tester", "tester"]
    with pytest.raises(store.ResourceSetupInvalid):
        store.prepare_batch(original, "test-key")


def test_release_scope_skips_frontend_and_docs_but_not_backend_inputs():
    spec = importlib.util.spec_from_file_location("azure_release_scope", ROOT / "scripts/azure_release_scope.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert not mod.affects_azure(["frontend/app/setup/page.tsx", "ScopePilot_documentation_v04/agents/Setup.md"])
    for p in ("backend/sql/001_setup_resources.sql", "Dockerfile", "scripts/deploy_azure.py",
              "frontend/lib/setup-agent-v5-schema.json", "ScopePilot_documentation_v04/mockdata/team.json"):
        assert mod.affects_azure([p])


def test_save_endpoints_require_key_and_are_disabled_by_default(monkeypatch):
    monkeypatch.setattr(api, "API_KEY", "test-key")
    monkeypatch.delenv("SETUP_COST_SAVE", raising=False)
    route = "/setup/resources/review"
    assert TestClient(api.app).post(route, json=draft()).status_code == 401
    owner = TestClient(api.app, headers={"X-API-Key": "test-key"})
    assert owner.post(route, json=draft()).status_code == 404
    assert owner.get("/setup/resources").status_code == 404


@pytest.fixture
def managed_setup(monkeypatch):
    monkeypatch.setenv("SETUP_COST_SAVE", "1")
    monkeypatch.setenv("SETUP_DATABASE_AUTH", "managed-identity")
    monkeypatch.delenv("SETUP_DATABASE_URL", raising=False)
    monkeypatch.setenv("SETUP_DATABASE_HOST", "synthetic-setup.postgres.database.azure.com")
    monkeypatch.setenv("SETUP_DATABASE_NAME", "setup_test")
    monkeypatch.setenv("SETUP_DATABASE_USER", "setup_runtime")
    monkeypatch.setattr(store.ssl, "get_default_verify_paths", lambda: SimpleNamespace(cafile="/mock/ca.pem"))


def test_managed_setup_requests_current_token_for_each_tls_connection(managed_setup, monkeypatch):
    import psycopg
    calls, scopes = [], []

    def get_token(scope):
        scopes.append(scope)
        return SimpleNamespace(token=f"fictional-{len(scopes)}")

    monkeypatch.setattr(store, "_managed_identity", lambda: SimpleNamespace(get_token=get_token))
    monkeypatch.setattr(psycopg, "connect", lambda **kwargs: calls.append(kwargs))
    store._connect()
    store._connect()
    assert scopes == ["https://ossrdbms-aad.database.windows.net/.default"] * 2
    assert [p.pop("password") for p in calls] == ["fictional-1", "fictional-2"]
    assert calls == [dict(
        host="synthetic-setup.postgres.database.azure.com", port=5432, dbname="setup_test",
        user="setup_runtime", sslmode="verify-full", sslrootcert="/mock/ca.pem", connect_timeout=5,
        options="-c statement_timeout=8000",
    )] * 2


@pytest.mark.parametrize("key,value", [
    ("SETUP_COST_SAVE", "0"),
    ("SETUP_DATABASE_AUTH", "unknown"),
    ("SETUP_DATABASE_HOST", "127.0.0.1"),
    ("SETUP_DATABASE_HOST", "x.postgres.database.azure.com,other"),
    ("SETUP_DATABASE_HOST", "x.postgres.database.azure.com.other.example"),
    ("SETUP_DATABASE_USER", "runtime?sslmode=disable"),
    ("SETUP_DATABASE_URL", "host=localhost dbname=setup_test"),
])
def test_managed_setup_fails_closed_without_requesting_identity(managed_setup, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    monkeypatch.setattr(store, "_managed_identity", lambda: pytest.fail("invalid config attempted identity"))
    with pytest.raises(store.ResourceSetupUnavailable):
        store._connect()


def test_managed_setup_does_not_expose_token_service_errors(managed_setup, monkeypatch):
    from azure.core.exceptions import AzureError

    def get_token(scope):
        raise AzureError("mock identity service detail")

    monkeypatch.setattr(store, "_managed_identity", lambda: SimpleNamespace(get_token=get_token))
    with pytest.raises(store.ResourceSetupUnavailable, match=r"^The Setup database identity is unavailable\.$"):
        store._connect()


def test_legacy_setup_dsn_remains_supported(managed_setup, monkeypatch):
    import psycopg
    calls = []
    local_dsn = "host=127.0.0.1 dbname=setup_test"
    monkeypatch.delenv("SETUP_DATABASE_AUTH")
    monkeypatch.setenv("SETUP_DATABASE_URL", local_dsn)
    monkeypatch.setattr(psycopg, "connect", lambda *args, **kwargs: calls.append((args, kwargs)))
    store._connect()
    assert calls == [((local_dsn,), dict(connect_timeout=5, options="-c statement_timeout=8000"))]


@pytest.fixture
def pg_client(monkeypatch):
    dsn = os.environ.get("SCOPEPILOT_TEST_PG")
    if not dsn:
        pytest.skip("Requires an isolated PostgreSQL test instance")
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    settings = conninfo_to_dict(dsn)
    assert settings["dbname"] == "setup_test", "Only a disposable setup_test database is allowed"
    assert settings["host"] in ("127.0.0.1", "localhost", "::1") or settings["host"].startswith("/tmp/"), (
        "Refusing non-local database")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS setup CASCADE")
        conn.execute((ROOT / "backend/sql/001_setup_resources.sql").read_text())
    monkeypatch.setattr(api, "API_KEY", "test-key")
    monkeypatch.setenv("SETUP_COST_SAVE", "1")
    monkeypatch.setenv("SETUP_DATABASE_URL", dsn)
    yield TestClient(api.app, headers={"X-API-Key": "test-key"}), dsn
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS setup CASCADE")


def test_postgres_review_then_atomic_approval_and_read_back(pg_client):
    client, dsn = pg_client
    import psycopg
    payload = draft()
    review = client.post("/setup/resources/review", json=payload)
    assert review.status_code == 200
    assert review.headers["cache-control"] == "no-store"
    assert client.get("/setup/resources").json() == {"resources": []}
    packet = {"draft": payload, "review_token": review.json()["review_token"], "confirmed": True}
    approved = client.post("/setup/resources/approve", json=packet)
    assert approved.status_code == 200 and approved.json()["saved"] is True
    assert approved.headers["cache-control"] == "no-store"
    assert client.post("/setup/resources/approve", json=packet).json() == approved.json()
    with psycopg.connect(dsn) as db:
        rows = db.execute("SELECT profile FROM setup.resource_costs").fetchall()
        assert len(rows) == 1
        assert set(rows[0][0]) == {"id", "label", "roles", "weekly_hours", "kind", "currency", "calculation_version", "annual_cost", "average_monthly_cost"}
    assert client.get("/setup/resources").json()["resources"][0]["average_monthly_cost"] == "321.09"

    # A batch containing a new resource and an already-approved resource rolls back in full.
    conflict = draft()
    conflict["resources"].append(deepcopy(payload["resources"][0]))
    again = client.post("/setup/resources/review", json=conflict).json()
    result = client.post("/setup/resources/approve", json={"draft": conflict, "review_token": again["review_token"], "confirmed": True})
    assert result.status_code == 409
    with psycopg.connect(dsn) as db:
        assert db.execute("SELECT count(*) FROM setup.approvals").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM setup.resource_costs").fetchone()[0] == 1

"""Runs the approval tests with requests and audit records in PostgreSQL.

Needs SCOPEPILOT_TEST_PG_DSN pointing at a disposable database; skipped otherwise.
"""

import os
from pathlib import Path

import pytest

from scopepilot import database
from scopepilot.pg_approval_store import PgRequestStore

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_approvals as file_tests  # noqa: E402

DSN = os.environ.get("SCOPEPILOT_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="SCOPEPILOT_TEST_PG_DSN not set")


@pytest.fixture()
def tmp_path(tmp_path_factory) -> PgRequestStore:
    import psycopg

    connection = psycopg.connect(DSN)
    database.migrate(connection)
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM runs.documents WHERE kind = 'requests'")
        cursor.execute("DELETE FROM runs.audit_log")
    connection.commit()
    root = tmp_path_factory.mktemp("approvals")
    store = PgRequestStore(root, connection=connection)
    yield store
    connection.close()


@pytest.fixture(autouse=True)
def audit_from_database(monkeypatch):
    # The file tests read audit.jsonl; here the audit lives in runs.audit_log.
    monkeypatch.setattr(file_tests, "audit", lambda store: store.audit_records())


# Re-run every file-store approval test against the PostgreSQL store.
# These two inject failures into file writes or check files on disk. Their PostgreSQL
# equivalents need a failure hook on the save path; until that is added they are skipped here.
_FILE_LAYOUT_ONLY = {
    "test_ensure_request_resumes_partial_request_folder",
    "test_interrupted_replacement_reconciles_to_one_pending_proposal",
}
for _name in dir(file_tests):
    if _name.startswith("test_"):
        _test = getattr(file_tests, _name)
        if _name in _FILE_LAYOUT_ONLY:
            _test = pytest.mark.skip(reason="file-layout failure injection; PostgreSQL equivalent pending")(_test)
        globals()[_name] = _test

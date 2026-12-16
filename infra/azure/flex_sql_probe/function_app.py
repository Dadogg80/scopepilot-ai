"""One bounded timer-only PostgreSQL smoke test, no HTTP ingress."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID

import azure.functions as func
from azure.identity import ManagedIdentityCredential
from azure.storage.blob import BlobClient

app = func.FunctionApp()
ROOT = Path(__file__).resolve().parent


@app.timer_trigger(schedule="0 */3 * * * *", arg_name="timer", run_on_startup=True, use_monitor=True)
def check_isolated_sql(timer: func.TimerRequest):
    if os.environ.get("SCOPEPILOT_SYNTHETIC_SQL") != "1":
        return
    fixture = UUID(os.environ["SETUP_SQL_SMOKE_FIXTURE"])
    if fixture.version != 4:
        raise ValueError("Expected a disposable UUIDv4 fixture")
    blob = BlobClient(
        account_url=os.environ["PROBE_STORAGE_URL"], container_name="probe-results",
        blob_name=f"sql-smoke-{fixture}.json",
        credential=ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"]),
    )
    if blob.exists():
        return
    status = {"checked_at": datetime.now(timezone.utc).isoformat(), "ok": False}
    # SQL runs with the Function App’s system identity; storage uses the
    # existing user-assigned identity above. Do not forward its client ID.
    sql_env = dict(os.environ)
    sql_env.pop("AZURE_CLIENT_ID", None)
    try:
        for phase in ("save", "reopen"):
            run = subprocess.run(
                [sys.executable, str(ROOT / "smoke_setup_postgres.py"), phase, str(fixture)],
                capture_output=True, text=True, timeout=45, check=False, cwd=ROOT, env=sql_env,
            )
            result = json.loads(run.stdout)
            status[phase] = {"ok": result.get("ok") is True and run.returncode == 0}
            if not status[phase]["ok"]:
                category = result.get("error_type", "")
                if isinstance(category, str) and category.isidentifier():
                    status[phase]["error_type"] = category
                break
            for count in ("approval_count", "resource_count"):
                if result.get(count) != 1:
                    raise ValueError("Unexpected fixture count")
                status[phase][count] = 1
        status["ok"] = all(status.get(p, {}).get("ok") for p in ("save", "reopen"))
    except Exception as exc:
        status["error_type"] = type(exc).__name__
    blob.upload_blob(json.dumps(status), overwrite=False)

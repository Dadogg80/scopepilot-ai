"""Synthetic, timer-only network probe. No HTTP endpoint, database login, or SQL."""
import json
import os
from datetime import datetime, timezone

import azure.functions as func
from azure.identity import ManagedIdentityCredential
from azure.storage.blob import BlobClient
from probe_postgres_tls import probe

app = func.FunctionApp()


@app.timer_trigger(schedule="0 */15 * * * *", arg_name="timer", run_on_startup=True, use_monitor=True)
def check_private_postgres(timer: func.TimerRequest):
    identity = ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"])
    storage = BlobClient(
        account_url=os.environ["PROBE_STORAGE_URL"],
        container_name="probe-results",
        blob_name="status.json",
        credential=identity,
    )
    if storage.exists():
        return
    result = {"checked_at": datetime.now(timezone.utc).isoformat(), "ok": False}
    try:
        result["tls"] = probe(os.environ["PROBE_DB_HOST"], os.environ["PROBE_DB_IP"])
        result["ok"] = True
    except Exception as exc:
        # Report only the failure type; never include connection, tenant or identity data.
        result["error_type"] = type(exc).__name__
    storage.upload_blob(json.dumps(result), overwrite=True)

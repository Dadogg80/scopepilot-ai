"""Private Blob storage for uploaded recordings, off by default, with retention as configuration.

Enabled only when RECORDINGS_BLOB_ENABLED=true. Blobs go to a private container (no public
access) and carry a retain-until timestamp in their metadata. Deletion happens through an Azure
lifecycle management rule on the container; this module does not delete blobs itself, and no
rule is deployed by this change.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_CONTAINER = "recordings"
DEFAULT_RETENTION_DAYS = 30


class RecordingStoreError(Exception):
    """The recording could not be stored; the caller must not continue as if it was."""


def enabled(environ=os.environ) -> bool:
    return environ.get("RECORDINGS_BLOB_ENABLED", "").strip().lower() == "true"


def retention_days(environ=os.environ) -> int:
    raw = environ.get("RECORDINGS_RETENTION_DAYS", "").strip()
    if not raw:
        return DEFAULT_RETENTION_DAYS
    days = int(raw)
    if not 1 <= days <= 365:
        raise RecordingStoreError("RECORDINGS_RETENTION_DAYS must be between 1 and 365")
    return days


def blob_name(now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y/%m/%d")
    return f"{stamp}/{uuid.uuid4().hex}.audio"


def store(audio: Path, *, client=None, environ=os.environ, now: datetime | None = None) -> str:
    """Upload one recording and return its blob name. Raises RecordingStoreError on failure."""
    if not enabled(environ):
        raise RecordingStoreError("Recording storage is disabled")
    account_url = environ.get("RECORDINGS_BLOB_ACCOUNT_URL", "").strip()
    if client is None and not account_url:
        raise RecordingStoreError("RECORDINGS_BLOB_ACCOUNT_URL is not set")
    current = now or datetime.now(timezone.utc)
    retain_until = (current + timedelta(days=retention_days(environ))).isoformat()
    name = blob_name(current)
    try:
        if client is None:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient

            service = BlobServiceClient(account_url=account_url, credential=DefaultAzureCredential())
            client = service.get_container_client(environ.get("RECORDINGS_CONTAINER", DEFAULT_CONTAINER))
        with audio.open("rb") as handle:
            client.upload_blob(name=name, data=handle, overwrite=False,
                               metadata={"retain_until": retain_until})
    except RecordingStoreError:
        raise
    except Exception:
        # Never surface raw SDK errors: they can include account details.
        raise RecordingStoreError("Recording upload failed") from None
    return name

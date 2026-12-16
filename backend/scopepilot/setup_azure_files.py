"""Owner-only Setup persistence on the already mounted Azure Files run volume."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
import errno
import hmac
import json
import os
import re
import time

from .config import setting

VERSION = 1
MAX_BYTES = 8 * 1024 * 1024


class FileSetupConflict(ValueError):
    """The requested approval or resource already exists."""


class FileSetupUnavailable(RuntimeError):
    """The explicit volume or its data is unavailable."""


def _mounted_root() -> Path:
    raw = setting("RUNS_DIR")
    volume = Path(raw)
    if not raw or not volume.is_absolute() or not volume.is_mount():
        raise FileSetupUnavailable("The Setup storage volume is not mounted.")
    return volume / ".scopepilot-setup"


@contextmanager
def _lease():
    # The serving runtime is a single Linux Azure Container App revision.
    # Use a separate lock file so atomic data replacement never changes the lock inode.
    import fcntl

    try:
        root = _mounted_root()
        root.mkdir(mode=0o700, exist_ok=True)
        with (root / "owner.lock").open("a+b") as lock:
            end = time.monotonic() + 2
            while True:
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as error:
                    if error.errno not in (errno.EACCES, errno.EAGAIN) or time.monotonic() >= end:
                        raise
                    time.sleep(0.025)
            yield root / "owner-v1.json"
    except (OSError, ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, FileSetupConflict):
            raise
        raise FileSetupUnavailable("The Setup storage volume is unavailable.") from None


def _read(path: Path) -> list[dict]:
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return []
    if len(raw) > MAX_BYTES:
        raise FileSetupUnavailable("The Setup storage file is too large.")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("batches"), list):
        raise FileSetupUnavailable("The Setup storage file is unreadable.")
    batches = data["batches"]
    for batch in batches:
        if (
            not isinstance(batch, dict)
            or not isinstance(batch.get("id"), str)
            or not isinstance(batch.get("receipt"), str)
            or re.fullmatch(r"[0-9a-f]{64}", batch["receipt"]) is None
            or not isinstance(batch.get("resources"), list)
            or any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in batch["resources"])
        ):
            raise FileSetupUnavailable("The Setup storage file is unreadable.")
    return batches


def _write(path: Path, batches: list[dict]) -> None:
    raw = json.dumps({"version": VERSION, "batches": batches}, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > MAX_BYTES:
        raise FileSetupUnavailable("The Setup storage file is too large.")
    scratch = None
    try:
        # The same directory ensures replacement is atomic on the mounted share.
        with NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as handle:
            scratch = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(scratch, path)
    finally:
        if scratch is not None:
            scratch.unlink(missing_ok=True)


def save(batch_id: str, receipt: str, rows: list[dict]) -> dict:
    with _lease() as path:
        batches = _read(path)
        for batch in batches:
            if batch["id"] == batch_id:
                if not hmac.compare_digest(batch["receipt"], receipt):
                    raise FileSetupConflict("This approval already belongs to another reviewed batch.")
                return {"approval_id": batch_id, "saved": True, "count": len(batch["resources"])}
        saved_ids = {row["id"] for batch in batches for row in batch["resources"]}
        if any(row["id"] in saved_ids for row in rows):
            raise FileSetupConflict("A resource is already saved. Review the current records.")
        # The approval receipt and its approved results commit together.
        _write(path, [*batches, {"id": batch_id, "receipt": receipt, "resources": rows}])
    return {"approval_id": batch_id, "saved": True, "count": len(rows)}


def reopen() -> dict:
    with _lease() as path:
        batches = _read(path)
    rows = [row for batch in reversed(batches) for row in sorted(batch["resources"], key=lambda resource: resource["id"])]
    return {"resources": rows[:200]}

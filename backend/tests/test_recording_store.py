from datetime import datetime, timezone
from pathlib import Path

import pytest

from scopepilot import recording_store


class FakeClient:
    def __init__(self, fail=False):
        self.uploads = []
        self.fail = fail

    def upload_blob(self, name, data, overwrite, metadata):
        if self.fail:
            raise RuntimeError("account https://secret.example failed")
        self.uploads.append((name, data.read(), overwrite, metadata))


@pytest.fixture()
def audio(tmp_path: Path) -> Path:
    path = tmp_path / "audio.wav"
    path.write_bytes(b"RIFF")
    return path


NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)


def test_disabled_by_default(audio):
    assert not recording_store.enabled({})
    with pytest.raises(recording_store.RecordingStoreError):
        recording_store.store(audio, client=FakeClient(), environ={})


def test_stores_privately_with_thirty_day_retention_by_default(audio):
    client = FakeClient()
    name = recording_store.store(audio, client=client, environ={"RECORDINGS_BLOB_ENABLED": "true"}, now=NOW)
    assert name.startswith("2026/12/17/") and name.endswith(".audio")
    uploaded_name, body, overwrite, metadata = client.uploads[0]
    assert (uploaded_name, body, overwrite) == (name, b"RIFF", False)
    assert metadata["retain_until"].startswith("2027-01-16")


def test_retention_is_configurable_and_bounded(audio):
    assert recording_store.retention_days({"RECORDINGS_RETENTION_DAYS": "7"}) == 7
    with pytest.raises(recording_store.RecordingStoreError):
        recording_store.retention_days({"RECORDINGS_RETENTION_DAYS": "0"})


def test_upload_failure_hides_sdk_details(audio):
    with pytest.raises(recording_store.RecordingStoreError) as error:
        recording_store.store(audio, client=FakeClient(fail=True), environ={"RECORDINGS_BLOB_ENABLED": "true"})
    assert "secret" not in str(error.value)

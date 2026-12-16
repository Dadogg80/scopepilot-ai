import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from scopepilot import setup_resource_store as store


def test_approved_setup_resource_survives_replay_and_fresh_process(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNS_DIR", str(tmp_path))
    monkeypatch.setenv("SETUP_STORAGE_BACKEND", "azure-files")
    monkeypatch.setenv("SETUP_COST_SAVE", "1")
    monkeypatch.setattr(Path, "is_mount", lambda self: self == tmp_path)
    draft = {
        "approval_id": str(uuid4()),
        "resources": [{
            "id": str(uuid4()), "label": "Fictional contractor", "roles": ["tester"], "weekly_hours": "4",
            "cost": {"kind": "contractor", "currency": "NOK", "monthly_cost": "321.09"},
        }],
    }
    key = "fixture-signing-key"
    review = store.prepare_batch(draft, key)
    packet = {"draft": draft, "review_token": review["review_token"], "confirmed": True}
    with pytest.raises(store.ResourceSetupInvalid):
        store.save_batch(dict(packet, confirmed=False), key)
    assert not (tmp_path / ".scopepilot-setup").exists()
    assert store.save_batch(packet, key)["count"] == 1
    assert store.save_batch(packet, key)["count"] == 1
    raw = json.loads((tmp_path / ".scopepilot-setup" / "owner-v1.json").read_text())
    assert len(raw["batches"]) == len(raw["batches"][0]["resources"]) == 1
    assert set(raw["batches"][0]) == {"id", "receipt", "resources"}
    assert "cost" not in raw["batches"][0]["resources"][0]
    script = """
import json, os
from pathlib import Path
from scopepilot import setup_resource_store
Path.is_mount = lambda self: self == Path(os.environ['RUNS_DIR'])
print(json.dumps(setup_resource_store.saved_resources()))
"""
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    reopened = subprocess.run([sys.executable, "-c", script], env=env, check=True, capture_output=True, text=True)
    assert json.loads(reopened.stdout) == {"resources": review["resources"]}
    monkeypatch.setattr(Path, "is_mount", lambda self: False)
    with pytest.raises(store.ResourceSetupUnavailable, match="not mounted"):
        store.saved_resources()

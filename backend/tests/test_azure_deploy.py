"""Synthetic deployment state transitions; never call Azure."""
import copy
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "deploy_azure", Path(__file__).resolve().parents[2] / "scripts" / "deploy_azure.py"
)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
OLD = d.REPO + "@sha256:" + "a" * 64
NEW = d.REPO + "@sha256:" + "b" * 64
SUFFIX = "git-abc123-1-1"


class FakeAzure:
    def __init__(self, monkeypatch):
        self.state = dict(id="/synthetic/app", status="Running", provisioning="Succeeded",
                          latest="old", mode="Multiple", fqdn="example.invalid", identity="SystemAssigned",
                          principal="synthetic", min=0, max=1,
                          containers=[dict(name="api", image=OLD, runs=["/app/runs"],
                                           mounts=[dict(name="runs", path="/app/runs", subPath=None)])],
                          volumes=[dict(name="runs", type="AzureFile", storage="runs", options="nobrl")])
        self.rows = [self.row("old")]
        self.events = []
        self.fail_new = False
        self.fail_rollback = False
        self.unsafe_update = False
        monkeypatch.setattr(d, "app", lambda: copy.deepcopy(self.state))
        monkeypatch.setattr(d, "revisions", lambda: copy.deepcopy(self.rows))
        monkeypatch.setattr(d, "az", self.az)
        monkeypatch.setattr(d, "rest", self.rest)
        monkeypatch.setattr(d, "healthy", self.healthy)
        monkeypatch.setattr(d, "wait_for", self.wait_for)

    @staticmethod
    def row(name):
        return dict(name=name, active=True, replicas=0, traffic=100, health="Healthy", provisioning="Provisioned")

    @staticmethod
    def wait_for(check, description, seconds=180):
        if not check():
            raise d.DeploymentError(description)

    def rest(self, state, action):
        self.events.append(action)
        if action == "stop":
            self.state["status"] = "Stopped"
            for row in self.rows:
                row["replicas"] = 0
        else:
            assert self.state["status"] == "Stopped"
            assert sum(r["active"] for r in self.rows) == 1
            assert all(r["replicas"] == 0 for r in self.rows)
            self.state["status"] = "Running"
            for row in self.rows:
                row["replicas"] = int(row["active"])

    def az(self, *args, **kwargs):
        if args[:3] == ("containerapp", "revision", "deactivate"):
            assert self.state["status"] == "Stopped"
            name = args[args.index("--revision") + 1]
            next(r for r in self.rows if r["name"] == name)["active"] = False
            self.events.append("deactivate")
        elif args[:2] == ("containerapp", "update"):
            assert self.state["status"] == "Stopped"
            assert all(not r["active"] and r["replicas"] == 0 for r in self.rows)
            name = d.APP + "--" + args[args.index("--revision-suffix") + 1]
            image = args[args.index("--image") + 1]
            for row in self.rows:
                row["traffic"] = 0
            self.state["latest"] = name
            self.state["containers"][0]["image"] = image
            self.rows.append(self.row(name))
            if self.unsafe_update:
                self.rows[0]["active"] = True
            self.events.append("update")
        else:
            pytest.fail("Unexpected Azure command")

    def healthy(self, state, name):
        return (not (self.fail_new and state["containers"][0]["image"] == NEW)
                and not (self.fail_rollback and state["containers"][0]["image"] == OLD)
                and d.only_target(name, ready=True))


@pytest.fixture
def azure(monkeypatch):
    return FakeAzure(monkeypatch)


def test_success(azure):
    d.deploy(NEW, SUFFIX)
    assert azure.events == ["stop", "deactivate", "update", "start"]
    assert azure.state["containers"][0]["image"] == NEW


def test_rollback_is_also_stop_before_start(azure):
    azure.fail_new = True
    with pytest.raises(d.DeploymentError, match="previous image restored"):
        d.deploy(NEW, SUFFIX)
    assert azure.events == ["stop", "deactivate", "update", "start"] * 2
    assert azure.state["containers"][0]["image"] == OLD


def test_unsafe_update_does_not_start(azure):
    azure.unsafe_update = True
    with pytest.raises(d.DeploymentError):
        d.deploy(NEW, SUFFIX)
    assert "start" not in azure.events
    assert azure.state["status"] == "Stopped"


def test_failed_rollback_stops_app(azure):
    azure.fail_new = azure.fail_rollback = True
    with pytest.raises(d.DeploymentError):
        d.deploy(NEW, SUFFIX)
    assert azure.state["status"] == "Stopped"
    assert azure.events[-1] == "stop"


@pytest.mark.parametrize("change", ["busy", "replicas", "identity", "mount", "tag", "stopped"])
def test_preflight_rejects_unsafe_state(azure, change):
    if change == "busy":
        azure.rows[0]["replicas"] = 1
    elif change == "replicas":
        azure.state["max"] = 2
    elif change == "identity":
        azure.state["identity"] = "None"
    elif change == "mount":
        azure.state["volumes"][0]["options"] = ""
    elif change == "tag":
        azure.state["containers"][0]["image"] = d.REPO + ":latest"
    elif change == "stopped":
        azure.state["status"] = "Stopped"
    with pytest.raises(d.DeploymentError):
        d.deploy(NEW, SUFFIX)
    assert not azure.events


def test_same_digest_is_noop(azure):
    d.deploy(OLD, SUFFIX)
    assert not azure.events

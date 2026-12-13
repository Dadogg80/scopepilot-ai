import pytest
from fastapi.testclient import TestClient

from scopepilot import api, progress

from test_approvals import result as approval_result


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "RUNS", tmp_path)

    def fake_chain(transcript, run_id, **options):
        with progress.step("proposal-agent"):
            pass
        given = approval_result(run_id=run_id)
        given["proposal"]["draft"]["valid_until"] = "2999-01-01"
        return given

    monkeypatch.setattr(api, "run_chain", fake_chain)
    return TestClient(api.app)


def start(client, **data):
    return client.post("/runs", data=data or {"transcript": "meeting"})


def test_a_run_goes_from_start_to_approval(client):
    assert client.get("/health").json() == {"status": "ok"}
    run_id = start(client).json()["run_id"]

    state = client.get(f"/runs/{run_id}").json()
    assert (state["status"], state["approval_status"]) == ("awaiting_approval", "awaiting_approval")
    assert state["steps"] == [{"name": "proposal-agent", "status": "done"}]

    proposal = client.get(f"/runs/{run_id}/proposal").json()
    assert proposal["document"] == "# Proposal\n" and "total_cost" not in str(proposal)
    assert client.post(f"/runs/{run_id}/contract", json={}).status_code == 409

    decision = {"decision": "approve", "by": "Ivo"}
    assert client.post(f"/runs/{run_id}/approval", json=decision).json()["status"] == "approved"
    assert client.post(f"/runs/{run_id}/approval", json=decision).status_code == 409
    assert client.get(f"/runs/{run_id}/proposal").json()["approved"] is True


def test_bad_input_and_foreign_callers_are_refused(client):
    assert client.post("/runs", data={}).status_code == 422
    assert start(client, transcript="x", market="XX").status_code == 422
    assert client.get("/runs/../secrets").status_code == 404
    assert client.get("/runs/not-an-id").status_code == 404
    assert client.post("/runs", data={"transcript": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


def test_a_failed_run_reports_a_safe_error(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("secret endpoint in message")

    monkeypatch.setattr(api, "run_chain", broken)
    state = client.get(f"/runs/{start(client).json()['run_id']}").json()

    assert state["status"] == "failed" and "secret" not in state["error"]

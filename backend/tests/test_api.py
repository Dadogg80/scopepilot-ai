import pytest
from fastapi.testclient import TestClient

from scopepilot import api, diagnostics, progress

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
    monkeypatch.setattr(api, "API_KEY", "test-key")
    return TestClient(api.app, headers={"X-API-Key": "test-key"})


def test_every_route_but_health_needs_the_key(client, monkeypatch):
    anonymous = TestClient(api.app)
    assert anonymous.get("/health").status_code == 200
    assert anonymous.get("/runs").status_code == 401
    assert anonymous.get("/runs", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/runs").status_code == 200

    monkeypatch.setattr(api, "API_KEY", "")
    assert client.get("/health").status_code == 200
    assert client.get("/runs").status_code == 503  # no key configured: refuse everything



def start(client, **data):
    return client.post("/runs", data=data or {"transcript": "meeting"})


def test_swagger_needs_a_local_opt_in_and_never_opens_the_api(client, monkeypatch):
    assert api.docs_enabled("1", ["localhost", "127.0.0.1"]) is True
    assert api.docs_enabled("", ["localhost"]) is False
    assert api.docs_enabled("1", ["localhost", "scopepilot.example.com"]) is False  # a hosted setup stays closed

    anonymous = TestClient(api.app)
    monkeypatch.setattr(api, "DOCS", False)  # whatever the developer's .env says
    assert anonymous.get("/docs").status_code == 401
    monkeypatch.setattr(api, "DOCS", True)
    assert anonymous.get("/docs").status_code != 401  # the page itself is open
    assert anonymous.get("/docs/").status_code != 401  # also with a trailing slash, which browsers add
    assert anonymous.get("/docs/../runs").status_code == 401
    assert anonymous.get("/runs").status_code == 401  # the calls still need the key


def test_a_run_goes_from_start_to_approval(client):
    assert client.get("/health").json() == {"status": "ok"}
    run_id = start(client).json()["run_id"]

    state = client.get(f"/runs/{run_id}").json()
    assert (state["status"], state["approval_status"]) == ("awaiting_approval", "awaiting_approval")
    (step,) = state["steps"]
    assert (step["name"], step["status"]) == ("proposal-agent", "done") and step["ended_at"] >= step["started_at"]
    assert client.get("/runs").json()[0]["status"] == "awaiting_approval"
    assert client.get("/runs").json()[0]["open_questions"] == 0
    assert client.post(f"/runs/{run_id}/retry").status_code == 409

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
    assert client.post(f"/runs/{state['id']}/retry").status_code == 202


def test_a_failed_run_can_be_retried_with_a_corrected_transcript(client, monkeypatch):
    seen = []

    def broken(transcript, **kwargs):
        seen.append(transcript)
        raise RuntimeError("boom")

    monkeypatch.setattr(api, "run_chain", broken)
    first = client.get(f"/runs/{start(client, transcript='original').json()['run_id']}").json()
    assert first["transcript"] == "original"

    retried = client.post(f"/runs/{first['id']}/retry", json={"transcript": "  corrected  "}).json()["run_id"]

    assert seen == ["original", "corrected"]
    assert client.get(f"/runs/{retried}").json()["transcript"] == "corrected"
    assert retried != first["id"]
    assert client.post(f"/runs/{first['id']}/retry", json={"transcript": "  "}).status_code == 409


def test_a_finished_run_can_be_run_again_only_with_a_changed_transcript(client):
    run_id = start(client).json()["run_id"]

    assert client.post(f"/runs/{run_id}/retry").status_code == 409
    again = client.post(f"/runs/{run_id}/retry", json={"transcript": "meeting\n\nAnswers"})
    assert again.status_code == 202
    assert client.get(f"/runs/{again.json()['run_id']}").json()["transcript"] == "meeting\n\nAnswers"

def test_audio_is_transcribed_and_not_kept(client, monkeypatch):
    seen = {}

    def fake(path):
        seen["path"] = path
        return {"duration_ms": 900, "segments": [{"speaker": "Speaker 1", "start_ms": 0, "text": "Hello"}]}

    monkeypatch.setattr(api, "transcribe", fake)
    reply = client.post("/transcriptions", files={"audio": ("meeting.wav", b"RIFF")})

    assert reply.json() == {"transcript": "[00:00] Speaker 1: Hello", "duration_ms": 900}
    assert not seen["path"].exists()


class BusyService:
    def __init__(self, error):
        self.error = error

    def report(self, runs):
        return {"generated_at": "now", "overall_status": "unknown", "checks": []}

    def deep(self, runs):
        raise self.error


def test_diagnostics_need_the_key_and_health_stays_public(client, monkeypatch):
    anonymous = TestClient(api.app)
    assert anonymous.get("/health").json() == {"status": "ok"}
    assert anonymous.get("/diagnostics").status_code == 401
    assert anonymous.post("/diagnostics/deep").status_code == 401
    assert anonymous.get("/diagnostics", headers={"X-API-Key": "wrong"}).status_code == 401

    monkeypatch.setattr(diagnostics, "service", BusyService(None))
    assert client.get("/diagnostics").status_code == 200
    assert client.get("/diagnostics/deep").status_code == 405  # only POST exists


def test_deep_diagnostics_refuses_overlap_and_too_frequent_runs(client, monkeypatch):
    monkeypatch.setattr(diagnostics, "service", BusyService(diagnostics.DiagnosticsBusy()))
    busy = client.post("/diagnostics/deep")
    assert busy.status_code == 409

    monkeypatch.setattr(diagnostics, "service", BusyService(diagnostics.DiagnosticsRateLimited(42)))
    limited = client.post("/diagnostics/deep")
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "42"
    assert "secret" not in limited.text

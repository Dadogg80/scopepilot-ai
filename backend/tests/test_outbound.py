import pytest

from scopepilot import outbound


class Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


MESSAGE = {"to": "customer@example.com", "subject": "Offer", "text": "Hello"}


def test_disabled_by_default_and_never_calls_the_network(monkeypatch):
    calls = []
    monkeypatch.setattr(outbound, "urlopen", lambda *a, **k: calls.append(a) or Response())
    transport = outbound.ResendTransport("key", "sender@example.com", environ={})
    with pytest.raises(outbound.OutboundDisabled):
        transport("v-1", MESSAGE)
    assert calls == []


def test_enabled_sends_once_with_the_version_as_idempotency_key(monkeypatch):
    seen = []

    def fake_urlopen(request, timeout):
        seen.append((request.get_header("Idempotency-key"), request.full_url))
        return Response()

    monkeypatch.setattr(outbound, "urlopen", fake_urlopen)
    transport = outbound.ResendTransport("key", "sender@example.com",
                                         environ={"OUTBOUND_SEND_ENABLED": "true"})
    transport("v-1", MESSAGE)
    assert seen == [("v-1", outbound.RESEND_URL)]


DRAFT_ENV = {"OUTBOUND_SEND_ENABLED": "true", "RESEND_API_KEY": "test-resend", "OUTBOUND_SENDER": "sender@example.com"}


def test_send_draft_sends_the_stored_version_once(tmp_path, monkeypatch):
    from scopepilot import drafts

    requests = []
    monkeypatch.setattr(outbound, "urlopen", lambda req, timeout: requests.append(req) or Response())
    drafts.save_version(tmp_path, "run-9", "offer", "Offer body")
    transport = outbound.transport_for("run-9", "offer", 1, MESSAGE["to"], "Offer", environ=DRAFT_ENV)
    record = drafts.send(tmp_path, "run-9", "offer", 1, transport)
    assert record["sent"] is True and len(requests) == 1
    assert requests[0].get_header("Idempotency-key") == "run-9:offer:1"
    with pytest.raises(drafts.DraftError):
        drafts.send(tmp_path, "run-9", "offer", 1, transport)
    assert len(requests) == 1


def test_send_draft_refuses_when_flag_or_config_missing(tmp_path, monkeypatch):
    from scopepilot import drafts

    calls = []
    monkeypatch.setattr(outbound, "urlopen", lambda *a, **k: calls.append(a) or Response())
    drafts.save_version(tmp_path, "run-10", "offer", "Offer body")
    with pytest.raises(outbound.OutboundDisabled):
        outbound.transport_for("run-10", "offer", 1, MESSAGE["to"], "Offer", environ={})
    with pytest.raises(outbound.OutboundDisabled):
        outbound.transport_for("run-10", "offer", 1, MESSAGE["to"], "Offer",
                               environ={"OUTBOUND_SEND_ENABLED": "true"})
    assert calls == []
    assert drafts.reopen(tmp_path, "run-10", "offer")["sent"] is False


def test_send_endpoint_is_404_while_disabled(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from scopepilot import api

    calls = []
    monkeypatch.delenv("OUTBOUND_SEND_ENABLED", raising=False)
    monkeypatch.setattr(outbound, "urlopen", lambda *a, **k: calls.append(a) or Response())
    monkeypatch.setattr(api, "API_KEY", "test-key")
    monkeypatch.setattr(api, "RUNS", tmp_path)
    client = TestClient(api.app)
    response = client.post("/runs/run-11/drafts/offer/1/send", json={"to": MESSAGE["to"], "subject": "Offer"},
                           headers={"x-api-key": "test-key"})
    assert response.status_code == 404 and calls == []


def test_send_endpoint_rejects_invalid_recipient_when_enabled(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from scopepilot import api

    for key, value in DRAFT_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(api, "API_KEY", "test-key")
    monkeypatch.setattr(api, "RUNS", tmp_path)
    client = TestClient(api.app)
    response = client.post("/runs/run-12/drafts/offer/1/send", json={"to": "not-an-address", "subject": "Offer"},
                           headers={"x-api-key": "test-key"})
    assert response.status_code == 422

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

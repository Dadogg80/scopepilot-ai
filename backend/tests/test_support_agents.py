from fastapi.testclient import TestClient

from scopepilot import api
from scopepilot.agents import support_agents


def test_disabled_by_default_and_never_calls_the_agent(monkeypatch):
    calls = []
    monkeypatch.setattr(support_agents, "call_agent", lambda *a, **k: calls.append(a) or {})
    monkeypatch.setenv("V2_SUPPORT_AGENTS", "")
    with __import__("pytest").raises(support_agents.SupportAgentsDisabled):
        support_agents.technical_answer("How do we size APIs?")
    assert calls == []


def test_enabled_calls_the_existing_agents_by_name(monkeypatch):
    calls = []
    monkeypatch.setattr(support_agents, "call_agent", lambda name, payload: calls.append(name) or {"ok": True})
    monkeypatch.setenv("V2_SUPPORT_AGENTS", "true")
    assert support_agents.team_overview({"people": []}) == {"ok": True}
    assert support_agents.technical_answer("q") == {"ok": True}
    assert calls == ["team-resource-agent", "technical-knowledge-agent"]


def test_endpoints_return_404_while_disabled(monkeypatch):
    monkeypatch.delenv("V2_SUPPORT_AGENTS", raising=False)
    monkeypatch.setattr(api, "API_KEY", "test-key")
    client = TestClient(api.app)
    headers = {"x-api-key": "test-key"}
    assert client.post("/support/technical-answer", json={"question": "q"}, headers=headers).status_code == 404
    assert client.post("/support/team-overview", json={}, headers=headers).status_code == 404

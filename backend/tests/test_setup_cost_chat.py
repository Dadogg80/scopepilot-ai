import pytest
from fastapi.testclient import TestClient

from scopepilot import api
from scopepilot.agents import setup_cost_chat


@pytest.mark.parametrize("payload", [
    {"step": "monthly_cost", "question": "Should I use 123 NOK?"},
    {"step": "invalid", "question": "What should I enter?"},
    {"step": "monthly_cost", "question": "What should I enter?", "monthly_cost": "123"},
    {"step": "monthly_cost", "question": "Please email test@example.invalid."},
])
def test_non_general_inputs_do_not_call_foundry(payload, monkeypatch):
    monkeypatch.setattr(setup_cost_chat, "setting", lambda _: pytest.fail("configured model was consulted"))
    with pytest.raises(setup_cost_chat.SetupQuestionInvalid):
        setup_cost_chat.explain_setup_question(payload)


def test_general_questions_are_disabled_by_default(monkeypatch):
    monkeypatch.setattr(setup_cost_chat, "setting", lambda _: "")
    with pytest.raises(setup_cost_chat.SetupQuestionUnavailable, match="not enabled"):
        setup_cost_chat.explain_setup_question({"step": "count", "question": "What is a resource?"})


def test_protected_setup_chat_calls_only_the_general_explanation(monkeypatch):
    monkeypatch.setattr(api, "API_KEY", "test-key")
    calls = []

    def explain(data):
        calls.append(data)
        return "Use the agreed invoice cost."

    monkeypatch.setattr(api, "explain_setup_question", explain)
    url = "/setup/resource-cost/question"
    payload = {"step": "monthly_cost", "question": "What does this mean?"}
    assert TestClient(api.app).post(url, json=payload).status_code == 401
    assert calls == []
    owner = TestClient(api.app, headers={"X-API-Key": "test-key"})
    result = owner.post(url, json=payload)
    assert result.json() == {"reply": "Use the agreed invoice cost."}
    assert result.headers["Cache-Control"] == "no-store"
    assert calls == [payload]


def test_foundry_gets_only_the_question_and_step_and_does_not_store(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    captured = {}
    def respond(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(usage=None, output_text='{"reply":"Use the agreed gross pay."}')

    monkeypatch.setattr(setup_cost_chat, "setting", {
        "SETUP_COST_CHAT": "1", "FOUNDRY_PROJECT_ENDPOINT": "https://example.invalid",
        "MODEL_DEPLOYMENT_NAME": "synthetic-test-deployment",
    }.get)
    monkeypatch.setattr(setup_cost_chat, "azure_credential", lambda: nullcontext(None))
    client = SimpleNamespace(responses=SimpleNamespace(create=respond))
    monkeypatch.setattr(setup_cost_chat, "AIProjectClient", lambda **_: nullcontext(
        SimpleNamespace(get_openai_client=lambda **_: nullcontext(client))))
    result = setup_cost_chat.explain_setup_question({
        "step": "gross_monthly_pay", "question": "Do you mean before tax?",
    })
    assert result == "Use the agreed gross pay."
    assert captured["store"] is False
    assert '"step": "gross_monthly_pay"' in captured["input"]
    assert '"question": "Do you mean before tax?"' in captured["input"]
    assert "previous_response_id" not in captured
    assert "tools" not in captured

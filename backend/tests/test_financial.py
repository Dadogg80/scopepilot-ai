import json
from contextlib import nullcontext
from datetime import date
from types import SimpleNamespace

import pytest

from scopepilot import mockdata, orchestrator
from scopepilot.agents import foundry_client
from scopepilot.guards import apply_financial_flags
from scopepilot.pricing_tool import MARKETS, price_estimate


def task(role, hours, kind="new_build", component_id=None):
    return {
        "id": "T",
        "type": kind,
        "role": role,
        "hours": hours,
        "low_hours": hours,
        "high_hours": hours,
        "component_id": component_id,
    }


# The golden case 01 estimate.
GOLDEN = {
    "tasks": [
        task("senior", 4, "reuse", "auth-basic"),
        task("mid", 24),
        task("mid", 12),
        task("designer", 10),
        task("tester", 12),
        task("pm", 8),
    ]
}


def test_golden_estimate_gives_the_golden_price():
    pricing = price_estimate(GOLDEN, "ES-IT")

    assert (pricing["total_cost"], pricing["total_price"]) == ("2309.56", "4048.50")
    assert (pricing["margin_percent"], pricing["status"]) == ("42.95", "green")
    json.dumps(pricing)  # it is sent back to the model


def test_every_market_in_the_tool_has_a_rate_card():
    for market in MARKETS:
        price_estimate(GOLDEN, market)


def test_native_test_rate_card_currency_reaches_the_quote(monkeypatch):
    source = mockdata._load

    def fixture_data(name):
        data = source(name)
        if "currency" in data:
            # A separate synthetic pricing basis denominated in NOK; no FX step.
            data["currency"] = "NOK"
        return data

    monkeypatch.setattr(mockdata, "_load", fixture_data)
    assert price_estimate(GOLDEN, "NO-UK")["currency"] == "NOK"


def test_cost_and_customer_rates_cannot_be_combined_across_currencies(monkeypatch):
    source = mockdata._load
    monkeypatch.setattr(mockdata, "_load", lambda name: {**source(name), "currency": "NOK"}
                        if name == "rate-cards.json" else source(name))
    with pytest.raises(ValueError, match="must use the same currency"):
        price_estimate(GOLDEN, "NO-UK")


class FakeClient:
    def __init__(self, replies):
        self.replies, self.requests = iter(replies), []
        self.conversations = SimpleNamespace(create=lambda: SimpleNamespace(id="conv"))
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        return next(self.replies)


def reply(text="", calls=()):
    output = [SimpleNamespace(type="function_call", **call) for call in calls]
    return SimpleNamespace(output=output, output_text=text, usage=None)


def fake_foundry(monkeypatch, replies):
    client = FakeClient(replies)
    project = SimpleNamespace(get_openai_client=lambda **options: nullcontext(client))
    monkeypatch.setattr(foundry_client, "setting", lambda name, default="": "https://example.invalid")
    monkeypatch.setattr(foundry_client, "azure_credential", lambda: nullcontext())
    monkeypatch.setattr(foundry_client, "AIProjectClient", lambda **kwargs: nullcontext(project))
    return client


CALL = {"name": "calculate_pricing", "call_id": "call-1", "arguments": '{"market": "ES-IT"}'}


def test_a_function_call_is_run_locally_and_sent_back(monkeypatch):
    client = fake_foundry(monkeypatch, [reply(calls=[CALL]), reply('{"summary": "ok"}')])

    result = foundry_client.call_agent("financial", {}, {"calculate_pricing": lambda market: {"market": market}})

    assert result == {"summary": "ok"}
    (sent,) = client.requests[1]["input"]
    assert sent == {"type": "function_call_output", "call_id": "call-1", "output": '{"market": "ES-IT"}'}
    assert client.requests[1]["conversation"] == "conv"


def test_unknown_tools_and_endless_loops_are_stopped(monkeypatch):
    fake_foundry(monkeypatch, [reply(calls=[CALL])])
    with pytest.raises(foundry_client.AgentError, match="unknown tool"):
        foundry_client.call_agent("financial", {})

    fake_foundry(monkeypatch, [reply(calls=[CALL])] * 10)
    with pytest.raises(foundry_client.AgentError, match="kept calling tools"):
        foundry_client.call_agent("financial", {}, {"calculate_pricing": lambda market: {}})


def chain(monkeypatch, use_tool, **options):
    """Run the chain with fake agents and all six steps switched on."""
    sent = {}

    def fake_call(name, content, tools=None):
        sent[name] = content
        if name == "estimation-agent":
            return GOLDEN
        if name == "financial" and use_tool:
            tools["calculate_pricing"](market="ES-IT")
        if name == "planning":
            return {"status": "blocked", "assignments": [], "hours_per_person": []}
        return {"status": "ready", "blocking_reasons": []}

    names = {"RESOURCE_PLANNING_AGENT_NAME": "planning", "FINANCIAL_AGENT_NAME": "financial"}
    monkeypatch.setattr(orchestrator, "setting", lambda name, default="": names.get(name, default))
    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    return orchestrator.run_chain("transcript", **options), sent


def test_chain_takes_the_price_from_the_calculator(monkeypatch):
    result, sent = chain(monkeypatch, use_tool=True)

    assert result["financial"]["pricing"]["total_price"] == "4048.50"
    assert result["resource_plan"] == sent["financial"]["resource_plan"]
    # The planner needs no salaries or rates.
    assert not [key for person in sent["planning"]["team"]["people"] for key in person if "Rate" in key or "Salary" in key or "Cost" in key]


def test_a_financial_answer_without_the_calculator_is_rejected(monkeypatch):
    with pytest.raises(foundry_client.AgentError, match="calculator"):
        chain(monkeypatch, use_tool=False)


def test_the_planner_gets_the_start_date(monkeypatch):
    _, sent = chain(monkeypatch, use_tool=True, start_date=date(2027, 1, 18))
    assert sent["planning"]["start_date"] == "2027-01-18"


@pytest.mark.parametrize(
    "today, expected",
    [(date(2026, 12, 13), date(2026, 12, 14)), (date(2026, 12, 14), date(2026, 12, 21))],
)
def test_default_start_is_the_next_monday(today, expected):
    assert orchestrator.next_monday(today) == expected


def test_the_flags_come_from_the_calculator():
    pricing = price_estimate(GOLDEN, "ES-IT")
    wrong = {"margin_status": "red", "approval_required": True, "below_floor": False}

    fixed, notes = apply_financial_flags(wrong, pricing)

    assert (fixed["margin_status"], fixed["approval_required"], fixed["below_floor"]) == ("green", False, False)
    assert len(notes) == 2

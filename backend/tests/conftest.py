import pytest

from scopepilot import orchestrator


@pytest.fixture
def four_steps(monkeypatch):
    """Switch off the steps after Estimation in tests about the earlier ones."""
    later = ("RESOURCE_PLANNING_AGENT_NAME", "FINANCIAL_AGENT_NAME", "RISK_QUALITY_AGENT_NAME")
    monkeypatch.setattr(orchestrator, "setting", lambda name, default="": "" if name in later else default)

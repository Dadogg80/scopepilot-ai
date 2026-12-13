import pytest

from scopepilot import orchestrator


@pytest.fixture
def four_steps(monkeypatch):
    """Switch off Resource Planning and Financial in tests about the earlier steps."""
    later = ("RESOURCE_PLANNING_AGENT_NAME", "FINANCIAL_AGENT_NAME")
    monkeypatch.setattr(orchestrator, "setting", lambda name, default="": "" if name in later else default)

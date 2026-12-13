import pytest

from scopepilot import orchestrator
from scopepilot.sizing import sum_tasks


@pytest.fixture(autouse=True)
def ready_made_estimates(monkeypatch):
    """Fake agents may answer with finished tasks, so that chain tests know the price."""
    real = orchestrator.size_estimate
    monkeypatch.setattr(
        orchestrator,
        "size_estimate",
        lambda counts, library: (
            {**counts, "totals": sum_tasks(counts["tasks"])[1]} if "tasks" in counts else real(counts, library)
        ),
    )


@pytest.fixture
def four_steps(monkeypatch):
    """Switch off the steps after Estimation in tests about the earlier ones."""
    later = ("RESOURCE_PLANNING_AGENT_NAME", "FINANCIAL_AGENT_NAME", "RISK_QUALITY_AGENT_NAME")
    monkeypatch.setattr(orchestrator, "setting", lambda name, default="": "" if name in later else default)

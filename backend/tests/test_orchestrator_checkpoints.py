from scopepilot import orchestrator
from scopepilot.stage_checkpoints import StageCheckpoints


def _cached(stage, payload, previous=None):
    executed, reused = [], []
    value = orchestrator._cached_agent(
        stage, f"{stage}-agent", payload, previous or {}, {}, {}, executed, reused
    )
    return value, executed, reused


def test_identical_input_resumes_from_checkpoint_without_calling_agent(tmp_path, monkeypatch):
    calls = []

    def fake_agent(name, payload):
        calls.append(name)
        return {"scope": ["a"], "input": payload}

    monkeypatch.setattr(orchestrator, "call_agent", fake_agent)
    token = orchestrator._STAGE_STORE.set(StageCheckpoints(tmp_path, "run-x"))
    try:
        first, executed, _ = _cached("scope_requirements", {"t": "meeting"})
        second, executed_again, reused = _cached("scope_requirements", {"t": "meeting"})
    finally:
        orchestrator._STAGE_STORE.reset(token)

    assert first == second
    assert calls == ["scope_requirements-agent"]
    assert executed_again == [] and reused == ["scope_requirements-agent"]


def test_changed_input_calls_the_agent_again(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, payload: calls.append(payload) or {"n": len(calls)})
    token = orchestrator._STAGE_STORE.set(StageCheckpoints(tmp_path, "run-y"))
    try:
        _cached("estimation_counts", {"v": 1})
        value, executed, _ = _cached("estimation_counts", {"v": 2})
    finally:
        orchestrator._STAGE_STORE.reset(token)

    assert len(calls) == 2
    assert value == {"n": 2} and executed == ["estimation_counts-agent"]


def test_without_a_store_behaviour_is_unchanged(monkeypatch):
    calls = []
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, payload: calls.append(name) or {"ok": True})
    _cached("risk_quality", {"x": 1})
    _cached("risk_quality", {"x": 1})
    assert len(calls) == 2

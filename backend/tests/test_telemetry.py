import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from scopepilot import orchestrator, telemetry


@pytest.fixture
def spans(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "_tracer", provider.get_tracer("test"))
    return exporter.get_finished_spans


def test_chain_span_has_status_but_no_content(spans, monkeypatch, four_steps):
    replies = iter([{"requirements": []}, {"status": "blocked", "blocking_reasons": ["secret reason"]}])
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, content: next(replies))

    result = orchestrator.run_chain("confidential transcript")

    (root,) = spans()
    assert root.name == "scopepilot.run_chain"
    assert root.attributes["run.id"] == result["run_id"]
    assert root.attributes["chain.status"] == "blocked"
    assert root.attributes["chain.blocking_reasons_count"] == 1
    assert "confidential" not in str(dict(root.attributes))
    assert "secret reason" not in str(dict(root.attributes))


def test_error_message_is_not_recorded(spans):
    with pytest.raises(ValueError):
        with telemetry.span("step"):
            raise ValueError("confidential detail")

    (failed,) = spans()
    assert failed.attributes["error.type"] == "ValueError"
    assert not failed.events
    assert failed.status.description is None


def test_architect_gets_scope_and_component_library(monkeypatch, four_steps):
    scope = {"status": "ready", "blocking_reasons": []}
    replies = iter([{}, scope, {"requirement_mapping": []}, {"tasks": [{"id": "T-1", "type": "new_build", "role": "mid", "hours": 1, "low_hours": 1, "high_hours": 1}]}])
    sent = []
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, content: sent.append(content) or next(replies))

    result = orchestrator.run_chain("transcript")

    assert sent[2]["scope"] == {}
    assert "auth-basic" in [item["id"] for item in sent[2]["component_library"]]
    assert result["solution_architecture"] == {"requirement_mapping": []}
    assert sent[3]["architecture"] == {"requirement_mapping": []}
    assert result["estimation"]["totals"] == {"new_build_hours": 1, "reuse_hours": 0}


def test_changed_clarification_context_reuses_unaffected_agent_outputs(monkeypatch, four_steps):
    scope = {
        "status": "ready",
        "blocking_reasons": [],
        "open_questions": [],
        "functional_requirements": [],
        "non_functional_requirements": [],
        "out_of_scope": [],
        "assumptions": [],
    }
    calls = []

    def fake_call(name, content):
        calls.append(name)
        if name == "meeting-intelligence-agent":
            return {"requirements": [], "decisions": [], "exclusions": [], "open_questions": []}
        if name == "scope-requirements-agent":
            return dict(scope)
        if name == "solution-architect-agent":
            return {"requirement_mapping": []}
        if name == "estimation-agent":
            return {"tasks": []}
        raise AssertionError(f"Unexpected agent: {name}")

    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    original = orchestrator.run_chain(
        "meeting",
        revision_context={"answers": []},
    )
    calls.clear()

    revised = orchestrator.run_chain(
        "meeting",
        revision_context={"answers": [{"clarification_id": "CL-1", "answer": "No integrations"}]},
        previous_result=original,
        previous_fingerprints=original["agent_input_fingerprints"],
    )

    assert calls == ["meeting-intelligence-agent", "scope-requirements-agent"]
    assert revised["executed_agents"] == calls
    assert revised["reused_agents"] == ["solution-architect-agent", "estimation-agent"]
    assert revised["execution_metrics"] == {"executed": 2, "reused": 2}


def test_revision_context_reaches_both_clarification_agents(monkeypatch, four_steps):
    meeting = {"requirements": [], "decisions": [], "exclusions": [], "open_questions": []}
    context = {
        "previous_customer_questions_and_answers": [{
            "status": "answered",
            "customer_answer": "North",
            "answers": [{"text": "North", "complete": True}],
        }],
        "submitted_customer_answers": [{"answer": "North", "complete": True}],
    }
    calls = []

    def fake_call(name, content):
        calls.append((name, content))
        if name == "meeting-intelligence-agent":
            return meeting
        if name == "scope-requirements-agent":
            return {"status": "blocked", "blocking_reasons": ["Synthetic scope blocker"]}
        raise AssertionError(f"Unexpected agent: {name}")

    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    orchestrator.run_chain("Current synthetic transcript", revision_context=context)

    assert calls == [
        ("meeting-intelligence-agent", {
            "transcript": "Current synthetic transcript",
            "revision_context": context,
        }),
        ("scope-requirements-agent", {
            "meeting_intelligence": meeting,
            "revision_context": context,
        }),
    ]


def test_root_span_sums_the_tokens_of_each_call(spans, monkeypatch, four_steps):
    def fake_call(name, content):
        with telemetry.span("agent.call") as current:
            telemetry.record_usage(current, 100, 10)
        return {"status": "blocked", "blocking_reasons": []}

    monkeypatch.setattr(orchestrator, "call_agent", fake_call)
    orchestrator.run_chain("transcript")

    *calls, root = spans()
    assert [c.attributes["gen_ai.usage.input_tokens"] for c in calls] == [100, 100]
    assert (root.attributes["tokens.input"], root.attributes["tokens.output"]) == (200, 20)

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

    assert sent[2]["scope"] == scope
    assert "auth-basic" in [item["id"] for item in sent[2]["component_library"]]
    assert result["solution_architecture"] == {"requirement_mapping": []}
    assert sent[3]["architecture"] == {"requirement_mapping": []}
    assert result["estimation"]["totals"] == {"new_build_hours": 1, "reuse_hours": 0}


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

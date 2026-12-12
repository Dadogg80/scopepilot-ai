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


def test_chain_span_has_status_but_no_content(spans, monkeypatch):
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

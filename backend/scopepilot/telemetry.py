"""OpenTelemetry tracing, sent to Application Insights when configured.

Without a connection string every span is a no-op, so nothing leaves the machine.
Attributes must never hold transcript text, customer data or secrets.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from .config import setting

_tracer = trace.get_tracer("scopepilot")
_configured = False
_totals: ContextVar[dict | None] = ContextVar("token_totals", default=None)


def configure() -> bool:
    """Start exporting traces. Call once from a script, never from library code."""
    global _configured
    connection_string = setting("APPLICATIONINSIGHTS_CONNECTION_STRING")
    if _configured or not connection_string:
        return _configured

    # Must be set before the instrumentation starts. Message content stays off,
    # also if .env or the shell says otherwise.
    os.environ["AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING"] = "true"
    os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] = "false"
    try:
        from azure.ai.projects.telemetry import AIProjectInstrumentor
        from azure.monitor.opentelemetry import configure_azure_monitor

        # Record every span: the Azure AI instrumentation (2.12.0) crashes on a
        # sampled-out span, and the default sampler drops some.
        configure_azure_monitor(
            connection_string=connection_string,
            logger_name="scopepilot",
            sampling_ratio=1.0,
            enable_live_metrics=False,
        )
        AIProjectInstrumentor().instrument(enable_content_recording=False)
    except Exception as error:  # the message may contain the connection string
        print(f"Tracing could not be started: {type(error).__name__}")
        return False
    _configured = True
    return True


def flush() -> None:
    """Send buffered spans before a short-lived script exits."""
    force_flush = getattr(trace.get_tracer_provider(), "force_flush", None)
    if _configured and force_flush:
        force_flush()


def record_usage(current: Span, input_tokens: int, output_tokens: int) -> None:
    """Token use of one agent call, also added to the run's total."""
    current.set_attribute("gen_ai.usage.input_tokens", input_tokens)
    current.set_attribute("gen_ai.usage.output_tokens", output_tokens)
    totals = _totals.get()
    if totals is not None:
        totals["input"] += input_tokens
        totals["output"] += output_tokens


@contextmanager
def token_totals(current: Span) -> Iterator[None]:
    """Put the sum of all recorded usage on a span, also when the run fails.

    The names differ from gen_ai.usage on purpose, so that a tool summing that
    across a trace does not count the total on top of the calls.
    """
    totals = {"input": 0, "output": 0}
    token = _totals.set(totals)
    try:
        yield
    finally:
        _totals.reset(token)
        current.set_attribute("tokens.input", totals["input"])
        current.set_attribute("tokens.output", totals["output"])


@contextmanager
def span(name: str, attributes: dict | None = None) -> Iterator[Span]:
    """A span that records duration and error type, never the error message."""
    start = perf_counter()
    with _tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except BaseException as error:
            current.set_attribute("error.type", type(error).__name__)
            current.set_status(Status(StatusCode.ERROR))
            raise
        finally:
            current.set_attribute("duration_ms", round((perf_counter() - start) * 1000))

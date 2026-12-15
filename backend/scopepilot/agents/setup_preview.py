"""Bounded Foundry smoke test. No customer input, tools, or configuration writes."""

import json
import math
from pathlib import Path
from threading import Lock
from time import monotonic

from azure.ai.projects import AIProjectClient

from .. import telemetry
from ..config import setting
from ..credentials import azure_credential

_SCHEMA_PATH = Path(__file__).resolve().parents[3] / "frontend/lib/setup-agent-v5-schema.json"
_AGENT = {"type": "agent_reference", "name": "setup-agent", "version": "5"}
_TEST_INPUT = (
    "Synthetic smoke test. Company: Example Consulting AS. No address or registration number supplied. "
    "Prepare the NOK rate card. TEST-1: Senior developer, 1200 NOK/hour. "
    "TEST-2: Designer, 90 EUR/hour. TEST-3: Tester, no rate supplied. No explicit margin."
)
_gate = Lock()
_next_call = 0.0


class SetupPreviewUnavailable(RuntimeError):
    pass


class SetupPreviewBusy(RuntimeError):
    pass


def _matches(value, schema: dict) -> bool:
    kinds = {dict: "object", list: "array", str: "string", bool: "boolean",
             type(None): "null", int: "number", float: "number"}
    kind = kinds.get(type(value))
    accepted = schema["type"]
    if kind not in ([accepted] if isinstance(accepted, str) else accepted):
        return False
    if "enum" in schema and not any(type(value) is type(item) and value == item for item in schema["enum"]):
        return False
    if type(value) is float and not math.isfinite(value):
        return False
    if kind == "array":
        return len(value) <= 50 and all(_matches(item, schema["items"]) for item in value)
    if kind == "object":
        properties = schema["properties"]
        return set(schema["required"]) <= value.keys() <= properties.keys() and all(
            _matches(item, properties[key]) for key, item in value.items()
        )
    return True


def _validate(text: str) -> dict:
    if len(text) > 16000:
        raise ValueError("Oversized setup response")
    value = json.loads(text)
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))["schema"]
    if not _matches(value, schema) or value["agentId"] != "setup-agent":
        raise ValueError("Invalid setup response")
    if any(value[key] is not None for key in ("runId", "taskId", "projectId", "scopeId", "inputVersion")):
        raise ValueError("Unexpected setup identifiers")
    return value


def get_setup_smoke_preview() -> dict:
    """One pinned call with synthetic input and no fallback to another agent."""
    global _next_call
    if setting("SETUP_FOUNDRY_SMOKE_TEST") != "1":
        raise SetupPreviewUnavailable("The live Setup test is disabled.")
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        raise SetupPreviewUnavailable("The live Setup test is not configured.")
    if not _gate.acquire(blocking=False):
        raise SetupPreviewBusy
    try:
        if monotonic() < _next_call:
            raise SetupPreviewBusy
        try:
            with (
                telemetry.span("setup.preview", {"agent.name": "setup-agent", "agent.version.requested": "5"}) as span,
                azure_credential() as credential,
                AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project,
                project.get_openai_client(timeout=30, max_retries=0) as client,
            ):
                response = client.responses.create(
                    input=_TEST_INPUT, extra_body={"agent_reference": _AGENT}, store=False,
                    max_output_tokens=2500,
                )
                if response.usage:
                    telemetry.record_usage(span, response.usage.input_tokens, response.usage.output_tokens)
                if response.status != "completed" or any(item.type != "message" for item in response.output):
                    raise ValueError("Unexpected setup response item")
                return _validate(response.output_text)
        except Exception:
            raise SetupPreviewUnavailable("Foundry did not return a usable Setup v5 proposal.") from None
        finally:
            _next_call = monotonic() + 30
    finally:
        _gate.release()

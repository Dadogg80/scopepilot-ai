"""Shared helper for calling agents in Microsoft Foundry.

Configuration comes from .env in the repository root.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ClientAuthenticationError
from azure.identity import AzureCliCredential

from .. import progress, telemetry
from ..config import setting
from ..estimate_checks import EstimateError
from ..proposal import ProposalError
from ..transcription import TranscriptionError

MAX_TOOL_ROUNDS = 5
# The OpenAI defaults (10 minutes, two retries) let one hung call stall a run for half an hour.
REQUEST_TIMEOUT_SECONDS = 180


class AgentError(RuntimeError):
    """Missing configuration or an unusable agent reply. Safe to print."""


def call_agent(agent_name: str, input: str | dict, tools: dict[str, Callable] | None = None) -> dict:
    """Send input to a Foundry agent and return its JSON reply.

    tools maps the names of the agent's function tools to local functions. Each
    function call is run here and its result sent back until the agent answers.
    """
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        raise AgentError("Missing in .env: FOUNDRY_PROJECT_ENDPOINT. Check the spelling against .env.example.")
    content = input if isinstance(input, str) else json.dumps(input, ensure_ascii=False)

    with progress.step(agent_name), telemetry.span("agent.call", {"agent.name": agent_name}) as current:
        with (
            AzureCliCredential() as credential,
            AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project,
            project.get_openai_client(
                agent_name=agent_name, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=1
            ) as client,
        ):
            conversation = client.conversations.create()
            message = [{"role": "user", "content": content}]
            responses = []
            try:
                for _ in range(MAX_TOOL_ROUNDS + 1):
                    response = client.responses.create(conversation=conversation.id, input=message)
                    responses.append(response)
                    calls = [item for item in getattr(response, "output", []) if item.type == "function_call"]
                    if not calls:
                        break
                    message = [_run_tool(agent_name, call, tools or {}) for call in calls]
                else:
                    raise AgentError(f"Agent '{agent_name}' kept calling tools without answering")
            finally:
                _record_responses(current, responses)

        text = response.output_text
        try:
            result = json.loads(text)
        except json.JSONDecodeError:
            raise AgentError(f"Agent '{agent_name}' did not return valid JSON: {text[:200]!r}") from None
        if not isinstance(result, dict):
            raise AgentError(f"Agent '{agent_name}' returned JSON that is not an object: {text[:200]!r}")
        return result


def _run_tool(agent_name: str, call, tools: dict[str, Callable]) -> dict:
    if call.name not in tools:
        raise AgentError(f"Agent '{agent_name}' called an unknown tool: {call.name!r}")
    with telemetry.span("tool.call", {"tool.name": call.name}):
        output = tools[call.name](**json.loads(call.arguments))
    return {"type": "function_call_output", "call_id": call.call_id, "output": json.dumps(output)}


def _record_responses(current, responses: list) -> None:
    """Token use summed over every round of one agent call."""
    usage = [response.usage for response in responses if getattr(response, "usage", None)]
    if usage:
        progress.usage(sum(item.input_tokens for item in usage), sum(item.output_tokens for item in usage))
        telemetry.record_usage(
            current, sum(item.input_tokens for item in usage), sum(item.output_tokens for item in usage)
        )
    for response in responses[-1:]:
        agent = getattr(response, "agent_reference", None) or getattr(response, "agent", None)
        version = agent.get("version") if isinstance(agent, dict) else getattr(agent, "version", None)
        if version:
            current.set_attribute("agent.version", str(version))


def describe_error(error: Exception) -> str:
    """Error text that never contains the endpoint or a token."""
    if isinstance(error, (AgentError, EstimateError, ProposalError, TranscriptionError)):
        return str(error)
    if isinstance(error, ClientAuthenticationError):
        return "Sign-in failed. Run 'az login' and try again."
    status = getattr(error, "status_code", None)
    hint = {
        401: " Run 'az login' and try again.",
        403: " No access: check your role on the Foundry project.",
        404: " Check the agent names and the endpoint in .env.",
    }.get(status, "")
    return f"The call failed: {type(error).__name__}" + (f" (HTTP {status})." if status else ".") + hint

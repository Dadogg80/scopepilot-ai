"""Shared helper for calling agents in Microsoft Foundry.

Configuration comes from .env in the repository root.
"""

from __future__ import annotations

import json

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ClientAuthenticationError
from azure.identity import DefaultAzureCredential

from .. import telemetry
from ..config import setting


class AgentError(RuntimeError):
    """Missing configuration or an unusable agent reply. Safe to print."""


def call_agent(agent_name: str, input: str | dict) -> dict:
    """Send input to a Foundry agent and return its JSON reply."""
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        raise AgentError("Missing in .env: FOUNDRY_PROJECT_ENDPOINT. Check the spelling against .env.example.")
    content = input if isinstance(input, str) else json.dumps(input, ensure_ascii=False)

    with telemetry.span("agent.call", {"agent.name": agent_name}) as current:
        with (
            DefaultAzureCredential() as credential,
            AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project,
            project.get_openai_client(agent_name=agent_name) as client,
        ):
            conversation = client.conversations.create()
            response = client.responses.create(
                conversation=conversation.id,
                input=[{"role": "user", "content": content}],
            )
        _record_response(current, response)

        text = response.output_text
        try:
            result = json.loads(text)
        except json.JSONDecodeError:
            raise AgentError(f"Agent '{agent_name}' did not return valid JSON: {text[:200]!r}") from None
        if not isinstance(result, dict):
            raise AgentError(f"Agent '{agent_name}' returned JSON that is not an object: {text[:200]!r}")
        return result


def _record_response(current, response) -> None:
    usage = getattr(response, "usage", None)
    if usage:
        current.set_attribute("tokens.input", usage.input_tokens)
        current.set_attribute("tokens.output", usage.output_tokens)
    agent = getattr(response, "agent_reference", None) or getattr(response, "agent", None)
    version = agent.get("version") if isinstance(agent, dict) else getattr(agent, "version", None)
    if version:
        current.set_attribute("agent.version", str(version))


def describe_error(error: Exception) -> str:
    """Error text that never contains the endpoint or a token."""
    if isinstance(error, AgentError):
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

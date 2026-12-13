"""Give the Financial agent in Foundry the calculate_pricing function tool.

The Foundry portal cannot define function tools, so this creates a new agent
version that equals the latest one plus the tool from scopepilot/pricing_tool.py.
Does nothing if the latest version already has it. Older versions are kept.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from azure.ai.projects import AIProjectClient  # noqa: E402
from azure.ai.projects.models import FunctionTool  # noqa: E402
from azure.identity import AzureCliCredential  # noqa: E402

from scopepilot.agents.foundry_client import describe_error, setting  # noqa: E402
from scopepilot.pricing_tool import TOOL_DEFINITION  # noqa: E402


def main() -> int:
    endpoint = setting("FOUNDRY_PROJECT_ENDPOINT")
    name = setting("FINANCIAL_AGENT_NAME", "financial-agent")
    if not endpoint:
        print("Missing in .env: FOUNDRY_PROJECT_ENDPOINT.")
        return 1
    tool = {key: value for key, value in TOOL_DEFINITION.items() if key != "type"}

    try:
        with AzureCliCredential() as credential, AIProjectClient(endpoint=endpoint, credential=credential) as project:
            latest = project.agents.get(name).versions.latest
            definition = latest.definition
            current = [dict(item) for item in definition.tools or []]
            if current == [dict(FunctionTool(**tool))]:
                print(f"{name} v{latest.version} already has the tool.")
                return 0
            if current:
                print(f"{name} v{latest.version} has other tools. Check it in Foundry before changing it.")
                return 1
            definition.tools = [FunctionTool(**tool)]
            created = project.agents.create_version(
                agent_name=name,
                definition=definition,
                metadata=latest.metadata,
                description=latest.description,
            )
    except Exception as error:
        print(describe_error(error))
        return 1

    print(f"Created {name} v{created.version} with calculate_pricing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""One test call to the model in Foundry. Never prints the endpoint or a token."""

import os
import sys
from pathlib import Path

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ClientAuthenticationError
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv


def main() -> int:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT")
    model = os.getenv("MODEL_DEPLOYMENT_NAME")
    if not endpoint or not model:
        values = {"FOUNDRY_PROJECT_ENDPOINT": endpoint, "MODEL_DEPLOYMENT_NAME": model}
        missing = ", ".join(name for name, value in values.items() if not value)
        print(f"Missing in .env: {missing}. Check the spelling against .env.example.")
        return 1

    try:
        with (
            DefaultAzureCredential() as credential,
            AIProjectClient(endpoint=endpoint, credential=credential) as project,
            project.get_openai_client() as client,
        ):
            response = client.responses.create(model=model, input="Answer in one word: are you working?")
    except ClientAuthenticationError:
        print("Sign-in failed. Run 'az login' and try again.")
        return 1
    except Exception as error:  # the error message may contain the endpoint
        status = getattr(error, "status_code", None)
        hint = {
            401: " Run 'az login' and try again.",
            403: " No access: check your role on the Foundry project.",
            404: " Check MODEL_DEPLOYMENT_NAME and the endpoint in .env.",
        }.get(status, "")
        print(f"The call failed: {type(error).__name__}" + (f" (HTTP {status})." if status else ".") + hint)
        return 1

    print(f"{model} replied: {response.output_text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

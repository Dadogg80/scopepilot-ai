"""Send a fictional meeting transcript to the Meeting Intelligence agent in Foundry.

Prints the agent's reply only, never the endpoint or a token.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scopepilot import telemetry  # noqa: E402
from scopepilot.agents.foundry_client import call_agent, describe_error, setting  # noqa: E402

# Synthetic data. The transcript is Norwegian on purpose.
TRANSCRIPT = """\
[00:01] Kari: Vi trenger en kundeportal med BankID. Det er et must.
[00:14] Ola: Skal kundene kunne se fakturaene sine der?
[00:19] Kari: Ja, gjerne, men det kan vente til fase to.
[00:31] Kari: Mobilapp skal vi ikke ha nå.
[00:40] Ola: Når må portalen være klar?
[00:44] Kari: Det vet jeg ikke ennå, jeg må avklare det internt.
"""


def main() -> int:
    agent_name = setting("MEETING_AGENT_NAME", "meeting-intelligence-agent")
    telemetry.configure()
    try:
        result = call_agent(agent_name, TRANSCRIPT)
    except Exception as error:
        print(describe_error(error))
        return 1
    finally:
        telemetry.flush()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

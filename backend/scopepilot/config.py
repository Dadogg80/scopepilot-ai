"""Settings from the environment and .env in the repository root."""

import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def setting(name: str, default: str = "") -> str:
    load_dotenv(ENV_FILE)
    return os.getenv(name) or default

"""Identify inputs that can change the deployed Azure backend or its release process."""

from __future__ import annotations

import argparse
import subprocess

_EXACT = {"Dockerfile", ".dockerignore", "requirements.txt", ".github/workflows/verify.yml",
          "frontend/lib/setup-agent-v5-schema.json"}
_PREFIX = ("backend/", "scripts/", "templates/", "ScopePilot_documentation_v04/mockdata/")


def affects_azure(paths: list[str]) -> bool:
    return any(p in _EXACT or p.startswith(_PREFIX) for p in paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline")
    parser.add_argument("head")
    args = parser.parse_args()
    try:
        subprocess.run(["git", "merge-base", "--is-ancestor", args.baseline, args.head], check=True, capture_output=True)
        result = subprocess.check_output(
            ["git", "diff", "--name-only", "--no-renames", "-z", args.baseline, args.head, "--"],
        )
        print("true" if affects_azure(result.decode("utf-8", "surrogateescape").split("\0")) else "false")
    except (subprocess.SubprocessError, OSError):
        # If deployment history cannot prove equivalence, build rather than skip.
        print("true")

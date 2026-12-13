"""Transcribe a meeting recording to a structured transcript in runs/."""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from scopepilot.agents.foundry_client import describe_error  # noqa: E402
from scopepilot.transcription import as_text, transcribe  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    try:
        transcript = transcribe(args.audio)
    except Exception as error:
        print(describe_error(error))
        return 1
    path = ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}-transcript.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    print(as_text(transcript))
    print(f"Saved to {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

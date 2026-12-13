"""Post-meeting transcription with Azure AI Speech (ADR-047, ADR-018).

Uses the fast transcription API on the Foundry resource itself, so there is no
extra resource and no key: sign-in is 'az login'. Norwegian and English, with
speaker separation and timestamps. Record only with the participants' consent.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

import requests
from azure.identity import AzureCliCredential

from . import telemetry
from .config import setting

API_VERSION = "2024-11-15"
LOCALES = ["nb-NO", "en-US"]
SCOPE = "https://cognitiveservices.azure.com/.default"


class TranscriptionError(RuntimeError):
    """Safe to print."""


def speech_endpoint() -> str:
    if endpoint := setting("SPEECH_ENDPOINT"):
        return endpoint.rstrip("/")
    host = urlparse(setting("FOUNDRY_PROJECT_ENDPOINT")).hostname or ""
    if not host.endswith(".services.ai.azure.com"):
        raise TranscriptionError("Set SPEECH_ENDPOINT or FOUNDRY_PROJECT_ENDPOINT in .env")
    return f"https://{host.split('.')[0]}.cognitiveservices.azure.com"


def transcribe(audio: Path, max_speakers: int = 6) -> dict:
    """Return the structured transcript of an audio file."""
    if not audio.is_file():
        raise TranscriptionError(f"No such audio file: {audio}")
    definition = {"locales": LOCALES, "diarization": {"enabled": True, "maxSpeakers": max_speakers}}
    url = f"{speech_endpoint()}/speechtotext/transcriptions:transcribe?api-version={API_VERSION}"

    with telemetry.span("speech.transcribe") as current:
        with AzureCliCredential() as credential:
            token = credential.get_token(SCOPE).token
        try:
            with audio.open("rb") as stream:
                response = requests.post(
                    url,
                    headers={"Authorization": f"Bearer {token}"},
                    files={"audio": (audio.name, stream), "definition": (None, json.dumps(definition))},
                    timeout=600,
                )
        except requests.RequestException as error:
            raise TranscriptionError(f"Could not reach Azure AI Speech: {type(error).__name__}") from None
        if response.status_code != 200:
            hint = " Check your role on the resource (Cognitive Services User)." if response.status_code in (401, 403) else ""
            raise TranscriptionError(f"Transcription failed (HTTP {response.status_code}).{hint}")
        transcript = structure(response.json(), audio.name)
        current.set_attribute("audio.duration_ms", transcript["duration_ms"])
        current.set_attribute("transcript.segments", len(transcript["segments"]))
    return transcript


def structure(response: dict, source: str) -> dict:
    """Speakers are numbers only: who they are must be confirmed by the owner (docs/05)."""
    segments = [
        {
            "speaker": f"Speaker {phrase.get('speaker', 1)}",
            "start_ms": phrase["offsetMilliseconds"],
            "end_ms": phrase["offsetMilliseconds"] + phrase["durationMilliseconds"],
            "locale": phrase.get("locale", ""),
            "text": phrase["text"],
        }
        for phrase in response.get("phrases", [])
        if phrase.get("text", "").strip()
    ]
    if not segments:
        raise TranscriptionError("No speech was recognised in the audio")
    return {"source": source, "duration_ms": response.get("durationMilliseconds", 0), "segments": segments}


def as_text(transcript: dict) -> str:
    """The form Meeting Intelligence reads: [mm:ss] Speaker N: text"""
    return "\n".join(
        f"[{s['start_ms'] // 60000:02d}:{s['start_ms'] // 1000 % 60:02d}] {s['speaker']}: {s['text']}"
        for s in transcript["segments"]
    )

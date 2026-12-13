import pytest

from scopepilot import transcription
from scopepilot.transcription import TranscriptionError, as_text, structure

RESPONSE = {
    "durationMilliseconds": 70000,
    "phrases": [
        {"speaker": 1, "offsetMilliseconds": 500, "durationMilliseconds": 2000, "locale": "nb-NO", "text": "Vi trenger en portal."},
        {"speaker": 2, "offsetMilliseconds": 65000, "durationMilliseconds": 1000, "locale": "en-US", "text": "Okay."},
    ],
}


class Credential:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get_token(self, scope):
        return type("Token", (), {"token": "fake"})


def test_speakers_and_timestamps_are_kept():
    transcript = structure(RESPONSE, "meeting.wav")

    assert [s["speaker"] for s in transcript["segments"]] == ["Speaker 1", "Speaker 2"]
    assert as_text(transcript) == "[00:00] Speaker 1: Vi trenger en portal.\n[01:05] Speaker 2: Okay."


def test_the_request_asks_for_both_languages_and_diarization(monkeypatch, tmp_path):
    audio = tmp_path / "meeting.wav"
    audio.write_bytes(b"RIFF")
    sent = {}

    def post(url, **options):
        sent.update(options, url=url)
        return type("Reply", (), {"status_code": 200, "json": lambda self: RESPONSE})()

    monkeypatch.setattr(transcription, "AzureCliCredential", Credential)
    monkeypatch.setattr(transcription.requests, "post", post)
    monkeypatch.setattr(transcription, "speech_endpoint", lambda: "https://example.invalid")

    transcription.transcribe(audio)

    definition = sent["files"]["definition"][1]
    assert "nb-NO" in definition and "en-US" in definition and '"diarization"' in definition


def test_errors(monkeypatch, tmp_path):
    with pytest.raises(TranscriptionError, match="No such"):
        transcription.transcribe(tmp_path / "missing.wav")
    with pytest.raises(TranscriptionError, match="No speech"):
        structure({"phrases": []}, "silent.wav")


def test_endpoint_comes_from_the_foundry_resource(monkeypatch):
    values = {"FOUNDRY_PROJECT_ENDPOINT": "https://abc.services.ai.azure.com/api/projects/p"}
    monkeypatch.setattr(transcription, "setting", lambda name, default="": values.get(name, default))
    assert transcription.speech_endpoint() == "https://abc.cognitiveservices.azure.com"

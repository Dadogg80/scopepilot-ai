import json
from contextlib import nullcontext
from types import SimpleNamespace

from scopepilot.agents import proposal_discussion as subject


def test_foundry_json_mode_has_an_explicit_format_instruction_in_the_input(monkeypatch):
    received = {}

    def responses_create(**kwargs):
        # Reproduce the provider's live HTTP 400 preflight on a plain question.
        assert kwargs["text"] == {"format": {"type": "json_object"}}
        assert "JSON" in kwargs["input"].splitlines()[0]
        data = json.loads(kwargs["input"].split("\n", 1)[1])
        assert data["conversation"] == [{"role": "user", "text": "Would scheduled delivery change the scope?"}]
        assert data["proposal_context"] == {"requirements": ["Manual sending only"]}
        assert not kwargs["store"] and "tools" not in kwargs
        received.update(kwargs)
        return SimpleNamespace(usage=None, output_text='{"reply":"Review scope first.","impact":"scope"}')

    client = SimpleNamespace(responses=SimpleNamespace(create=responses_create))
    project = SimpleNamespace(get_openai_client=lambda **_: nullcontext(client))
    monkeypatch.setattr(subject, "azure_credential", lambda: nullcontext(None))
    monkeypatch.setattr(subject, "AIProjectClient", lambda **_: nullcontext(project))
    monkeypatch.setattr(subject, "setting", lambda name: {
        "FOUNDRY_PROJECT_ENDPOINT": "https://example.invalid",
        "MODEL_DEPLOYMENT_NAME": "existing-model",
    }[name])

    result = subject.discuss_proposal({"requirements": ["Manual sending only"]}, [
        {"role": "user", "text": "Would scheduled delivery change the scope?"},
    ])
    assert result == ("scope", "Review scope first.")
    assert received["model"] == "existing-model"

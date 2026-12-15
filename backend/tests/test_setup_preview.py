import json
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from scopepilot import api
from scopepilot.agents import setup_preview as setup


def test_endpoint_requires_key_and_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(api, "API_KEY", "fixture")
    monkeypatch.setattr(setup, "setting", lambda key: "")
    client = TestClient(api.app)
    url = "/setup/company-pricing/test"
    assert client.post(url).status_code == 401
    assert client.post(url, headers={"X-API-Key": "fixture"}).status_code == 503
    assert client.get(url, headers={"X-API-Key": "fixture"}).status_code == 405


@pytest.fixture
def payload():
    def field(value=None):
        return {"value": value, "rawValue": None, "sourceReference": None}
    return {
        **dict.fromkeys(("runId", "taskId", "projectId", "scopeId", "inputVersion")),
        "agentId": "setup-agent", "status": "needs_clarification", "approvalRequired": True,
        **{key: [] for key in ("sourceReferences", "assumptions", "openQuestions", "risks", "warnings", "nextActions")},
        "result": {"summary": "Synthetic", "companyPricingProposal": {
            "version": "company-pricing-proposal/v1", "approval": "owner_required",
            "company": {"name": field("Example Consulting AS"), "address": field(), "registrationNumber": field()},
            "rateCard": {"intendedStatus": "active", "currency": field("NOK"), "roles": []},
            "targetMarginPercent": {**field(35), "origin": "suggested_default"},
        }},
    }


def test_validation_rejects_bad_envelopes(payload):
    assert setup._validate(json.dumps(payload)) == payload
    for update in ({"approvalRequired": False}, {"runId": "invented"}, {"agentId": None}, {"extra": True}):
        with pytest.raises(ValueError):
            setup._validate(json.dumps(payload | update))
    malformed = deepcopy(payload)
    malformed["result"]["companyPricingProposal"]["targetMarginPercent"]["value"] = True
    with pytest.raises(ValueError):
        setup._validate(json.dumps(malformed))


def test_fixed_version_no_caller_input_no_retry_or_service_storage(monkeypatch, payload, tmp_path):
    monkeypatch.setattr(api, "API_KEY", "fixture")
    monkeypatch.setattr(api, "RUNS", tmp_path)
    monkeypatch.setattr(setup, "_next_call", 0.0)
    monkeypatch.setattr(setup, "setting", lambda key: "1" if key == "SETUP_FOUNDRY_SMOKE_TEST" else "https://example.invalid")
    monkeypatch.setattr(setup, "azure_credential", lambda: nullcontext(object()))
    create = Mock(return_value=SimpleNamespace(status="completed", output=[SimpleNamespace(type="message")],
                                               output_text=json.dumps(payload), usage=None))
    get_client = Mock(return_value=nullcontext(SimpleNamespace(responses=SimpleNamespace(create=create))))
    monkeypatch.setattr(setup, "AIProjectClient", lambda **kwargs: nullcontext(SimpleNamespace(get_openai_client=get_client)))
    client = TestClient(api.app, headers={"X-API-Key": "fixture"})
    url = "/setup/company-pricing/test"
    result = client.post(url, json={"text": "do not send this to Foundry"})
    assert result.status_code == 200
    assert result.json() == payload
    create.assert_called_once_with(input=setup._TEST_INPUT, extra_body={"agent_reference": {
        "type": "agent_reference", "name": "setup-agent", "version": "5",
    }}, store=False, max_output_tokens=2500)
    get_client.assert_called_once_with(timeout=30, max_retries=0)
    assert client.post(url).status_code == 429
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(setup, "_next_call", 0.0)
    create.return_value.output = [SimpleNamespace(type="function_call")]
    assert client.post(url).status_code == 503


def test_provider_error_is_not_exposed(monkeypatch):
    monkeypatch.setattr(setup, "_next_call", 0.0)
    monkeypatch.setattr(setup, "setting", lambda key: "1")
    monkeypatch.setattr(setup, "azure_credential", Mock(side_effect=RuntimeError("private provider context")))
    with pytest.raises(setup.SetupPreviewUnavailable, match="did not return a usable"):
        setup.get_setup_smoke_preview()

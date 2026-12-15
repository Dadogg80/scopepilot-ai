import json

import pytest
from fastapi.testclient import TestClient

from scopepilot import api, company_pricing, pricing_tool

ROLES = ("senior", "mid", "junior", "designer", "tester", "pm")
BUILT = {"tasks": [{"type": "new_build", "role": "senior", "hours": "2"}]}


def fake_basis(version, *, sales="2222", currency="NOK"):
    return {
        "version": version,
        "approval": "owner_approved",
        "sales": {"currency": "NOK", "hourly": dict.fromkeys(ROLES, sales)},
        "costs": {"currency": currency, "hourly": dict.fromkeys(ROLES, "555")},
    }


@pytest.fixture
def config(monkeypatch, tmp_path):
    directory = tmp_path / "private"
    directory.mkdir()
    monkeypatch.setenv("COMPANY_NOK_BASIS_DIRECTORY", str(directory))
    monkeypatch.setenv("COMPANY_NOK_ACTIVE_VERSION", "sample-1")
    for version, sales in [("sample-1", "2222"), ("sample-2", "3333")]:
        (directory / f"{version}.json").write_text(json.dumps(fake_basis(version, sales=sales)))
    return directory


def test_version_is_pinned_and_legacy_markets_keep_their_currency(config, monkeypatch):
    reference = company_pricing.active_reference("NO-UK")
    basis = company_pricing.resolve_reference(reference)
    price = pricing_tool.price_estimate(BUILT, "NO-UK", basis=basis)
    assert price["currency"] == "NOK"
    assert price["rate_card_version"] == "sample-1"
    assert price["total_price"] == "5110.60"
    monkeypatch.setenv("COMPANY_NOK_ACTIVE_VERSION", "sample-2")
    assert company_pricing.resolve_reference(reference) == basis
    assert company_pricing.active_reference("NO-UK")["version"] == "sample-2"
    assert company_pricing.active_reference("ES-IT") is None
    assert pricing_tool.price_estimate(BUILT, "ES-IT")["currency"] == "EUR"
    (config / "sample-1.json").write_text(json.dumps(fake_basis("sample-1", sales="5555")))
    with pytest.raises(company_pricing.CompanyPricingUnavailable, match="version changed"):
        company_pricing.resolve_reference(reference)


@pytest.mark.parametrize("mutation", ["eur", "no_cost_role", "unapproved", "invalid_amount", "duplicates"])
def test_invalid_private_config_fails_closed_without_disclosure(config, mutation):
    version = "sample-1"
    sample = fake_basis(version)
    if mutation == "eur":
        sample["costs"]["currency"] = "EUR"
    elif mutation == "no_cost_role":
        sample["costs"]["hourly"].pop("pm")
    elif mutation == "unapproved":
        sample["approval"] = "draft"
    elif mutation == "invalid_amount":
        sample["sales"]["hourly"]["pm"] = "secret-fixture-string"
    if mutation == "duplicates":
        raw = json.dumps(sample).replace('"approval": "owner_approved"', '"approval": "draft", "approval": "owner_approved"')
    else:
        raw = json.dumps(sample)
    (config / "sample-1.json").write_text(raw)
    with pytest.raises(company_pricing.CompanyPricingUnavailable) as exc:
        company_pricing.active_reference("NO-UK")
    assert "secret-fixture-string" not in str(exc.value)
    assert str(config) not in str(exc.value)


def test_new_projects_capture_active_version_but_retries_and_older_projects_do_not_switch(config, monkeypatch, tmp_path):
    runs = tmp_path / "runs"
    monkeypatch.setattr(api, "RUNS", runs)
    monkeypatch.setattr(api, "API_KEY", "local-fixture")
    monkeypatch.setattr(api, "_execute", lambda state, transcript, audio, options, fd: api._release_file_lock(fd))
    client = TestClient(api.app, headers={"X-API-Key": "local-fixture"})

    def launch():
        response = client.post("/runs", data={"market": "NO-UK", "transcript": "A synthetic meeting"})
        assert response.status_code == 202
        return api._load(response.json()["run_id"])

    monkeypatch.setenv("COMPANY_NOK_ACTIVE_VERSION", "")
    old = launch()
    assert "company_pricing_reference" not in old["input"]
    monkeypatch.setenv("COMPANY_NOK_ACTIVE_VERSION", "sample-1")
    new = launch()
    assert new["input"]["company_pricing_reference"]["version"] == "sample-1"
    monkeypatch.setenv("COMPANY_NOK_ACTIVE_VERSION", "sample-2")
    assert launch()["input"]["company_pricing_reference"]["version"] == "sample-2"
    for source, expected in [(old, None), (new, new["input"]["company_pricing_reference"])]:
        source["status"] = "failed"
        api._save(source)
        response = client.post(f"/runs/{source['id']}/retry")
        assert response.status_code == 202
        assert api._load(response.json()["run_id"])["input"].get("company_pricing_reference") == expected
    assert "company_pricing_reference" not in client.get(f"/runs/{new['id']}").json()


def test_financial_stage_uses_only_pinned_nok_basis(config, monkeypatch):
    from scopepilot import orchestrator

    basis = company_pricing.resolve_reference(company_pricing.active_reference("NO-UK"))

    def mock_financial(agent_name, input, tools):
        assert agent_name == "fixture-financial"
        assert set(input) == {"market", "estimate", "resource_plan"}
        quote = tools["calculate_pricing"](market=input["market"])
        assert quote["currency"] == "NOK"
        assert quote["rate_card_version"] == "sample-1"
        assert "sales" not in quote and "costs" not in quote
        return {}

    monkeypatch.setattr(orchestrator, "call_agent", mock_financial)
    monkeypatch.setattr(orchestrator, "apply_financial_flags", lambda assessment, quote: (assessment, []))
    result = orchestrator._price("fixture-financial", "NO-UK", BUILT, None, basis=basis)
    assert result["pricing"]["total_price"] == "5110.60"
    assert result["pricing"]["currency"] == "NOK"

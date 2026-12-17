import multiprocessing
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from scopepilot import api, approvals, diagnostics, orchestrator, progress, recording_store

from test_approvals import result as approval_result


def _hold_file_lock(path, entered, release):
    descriptor = api._try_acquire_file_lock(Path(path))
    if descriptor is None:
        entered.set()
        return
    try:
        entered.set()
        release.wait(5)
    finally:
        api._release_file_lock(descriptor)


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "RUNS", tmp_path)

    def fake_chain(transcript, run_id, **options):
        with progress.step("proposal-agent"):
            pass
        given = approval_result(run_id=run_id)
        given["proposal"]["draft"]["version"] = options.get("proposal_version", "1")
        given["proposal"]["draft"]["valid_until"] = "2999-01-01"
        return given

    monkeypatch.setattr(api, "run_chain", fake_chain)
    monkeypatch.setattr(api, "API_KEY", "test-key")
    return TestClient(api.app, headers={"X-API-Key": "test-key"})


def test_every_route_but_health_needs_the_key(client, monkeypatch):
    anonymous = TestClient(api.app)
    assert anonymous.get("/health").status_code == 200
    assert anonymous.get("/runs").status_code == 401
    assert anonymous.get("/runs", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/runs").status_code == 200

    monkeypatch.setattr(api, "API_KEY", "")
    assert client.get("/health").status_code == 200
    assert client.get("/runs").status_code == 503  # no key configured: refuse everything



def start(client, **data):
    return client.post("/runs", data=data or {"transcript": "meeting"})


def test_swagger_needs_a_local_opt_in_and_never_opens_the_api(client, monkeypatch):
    assert api.docs_enabled("1", ["localhost", "127.0.0.1"]) is True
    assert api.docs_enabled("", ["localhost"]) is False
    assert api.docs_enabled("1", ["localhost", "scopepilot.example.com"]) is False  # a hosted setup stays closed

    anonymous = TestClient(api.app)
    monkeypatch.setattr(api, "DOCS", False)  # whatever the developer's .env says
    assert anonymous.get("/docs").status_code == 401
    monkeypatch.setattr(api, "DOCS", True)
    assert anonymous.get("/docs").status_code != 401  # the page itself is open
    assert anonymous.get("/docs/").status_code != 401  # also with a trailing slash, which browsers add
    assert anonymous.get("/docs/../runs").status_code == 401
    assert anonymous.get("/runs").status_code == 401  # the calls still need the key


def test_a_run_goes_from_start_to_approval(client):
    assert client.get("/health").json() == {"status": "ok"}
    run_id = start(client).json()["run_id"]

    state = client.get(f"/runs/{run_id}").json()
    assert (state["status"], state["approval_status"]) == ("awaiting_approval", "awaiting_approval")
    assert state["lineage_id"] == run_id
    assert state["parent_run_id"] is None
    assert state["lineage_history"][0]["id"] == run_id
    (step,) = state["steps"]
    assert (step["name"], step["status"]) == ("proposal-agent", "done") and step["ended_at"] >= step["started_at"]
    assert client.get("/runs").json()[0]["status"] == "awaiting_approval"
    assert client.get("/runs").json()[0]["open_questions"] == 0
    assert client.post(f"/runs/{run_id}/retry").status_code == 409

    proposal = client.get(f"/runs/{run_id}/proposal").json()
    assert proposal["document"] == "# Proposal\n" and "total_cost" not in str(proposal)
    assert client.post(f"/runs/{run_id}/contract", json={}).status_code == 409

    decision = {"decision": "approve", "by": "Ivo"}
    assert client.post(f"/runs/{run_id}/approval", json=decision).json()["status"] == "approved"
    assert client.post(f"/runs/{run_id}/approval", json=decision).status_code == 409
    assert client.get(f"/runs/{run_id}/proposal").json()["approved"] is True


def test_successful_rerun_supersedes_proposal_and_exposes_lineage_history(client):
    first_reply = start(client).json()
    first_id = first_reply["run_id"]
    retried = client.post(f"/runs/{first_id}/retry", json={"transcript": "revised meeting"})
    assert retried.status_code == 202
    second_reply = retried.json()
    second_id = second_reply["run_id"]

    assert second_reply == {
        "run_id": second_id,
        "lineage_id": first_id,
        "parent_run_id": first_id,
        "supersedes_run_id": None,
    }
    first = client.get(f"/runs/{first_id}").json()
    second = client.get(f"/runs/{second_id}").json()
    assert first["approval_status"] == "superseded"
    assert second["lineage_id"] == first_id
    assert second["parent_run_id"] == first_id
    assert second["supersedes_run_id"] == first_id
    assert [item["id"] for item in second["lineage_history"]] == [first_id, second_id]
    assert [item["proposal_version"] for item in second["lineage_history"]] == ["1", "2"]
    assert client.get(f"/runs/{first_id}/proposal").json()["status"] == "superseded"
    assert client.post(f"/runs/{first_id}/approval", json={"decision": "approve", "by": "Ivo"}).status_code == 409
    summary = {item["id"]: item for item in client.get("/runs").json()}
    assert summary[first_id]["status"] == "superseded"
    assert summary[second_id]["supersedes_run_id"] == first_id


def test_clarification_answers_keep_lineage_history_and_resolve_only_after_agent_review(client, monkeypatch):
    calls = []

    def chain(transcript, run_id, **options):
        calls.append((transcript, options))
        result = approval_result(run_id=run_id)
        result["meeting_intelligence"] = {
            "requirements": [{"id": "REQ-1", "text": "Billing integration", "source_quote": "Synthetic source"}],
            "decisions": [],
            "open_questions": [
                {"id": "OQ-1", "text": "Which external systems are required?", "source_quote": "Synthetic source"}
            ],
        }
        result["scope_requirements"] = {
            "status": "ready",
            "assumptions": [],
            "open_questions": [{"id": "SOQ-1", "text": "What integrations are needed?", "blocking": True}],
        }
        result["execution_metrics"] = {"executed": 2, "reused": 3}
        result["executed_agents"] = ["meeting-intelligence-agent", "scope-requirements-agent"]
        result["reused_agents"] = ["solution-architect-agent", "estimation-agent", "risk-quality-agent"]
        return result

    monkeypatch.setattr(api, "run_chain", chain)
    source_id = start(client, transcript="Synthetic customer meeting").json()["run_id"]
    source = client.get(f"/runs/{source_id}").json()
    [original] = source["clarifications"]
    assert original["status"] == "open"
    assert original["priority"] == "blocking"
    assert len(original["sources"]) == 2
    assert source["transcript"] == "Synthetic customer meeting"

    retried = client.post(
        f"/runs/{source_id}/retry",
        json={"answers": [{"clarification_id": original["id"], "answer": "Billing system X", "complete": True}]},
    )
    assert retried.status_code == 202
    child_id = retried.json()["run_id"]
    child = client.get(f"/runs/{child_id}").json()
    [resolved] = child["clarifications"]
    assert resolved["id"] == original["id"]
    assert resolved["status"] == "resolved"
    assert resolved["customer_answer"] == "Billing system X"
    assert resolved["answer_history"][0]["answer"] == "Billing system X"
    assert "repeated question added no new evidence" in resolved["resolution_reason"]
    assert resolved["events"][-1]["kind"] == "resolved"
    assert resolved["sources"][-1]["run_id"] == child_id
    assert child["clarification_progress"]["meaningful_progress"] is True
    assert child["clarification_progress"]["resolved_questions"] == 1
    assert child["execution_metrics"] == {"executed": 2, "reused": 3}
    assert child["executed_agents"] == ["meeting-intelligence-agent", "scope-requirements-agent"]
    assert calls[1][1]["revision_context"]["original_transcript"] == "Synthetic customer meeting"
    assert calls[1][1]["revision_context"]["previous_customer_questions_and_answers"][0]["customer_answer"] == "Billing system X"
    assert calls[1][1]["revision_context"]["submitted_customer_answers"][0]["answer"] == "Billing system X"
    assert child["transcript"] == "Synthetic customer meeting"


def test_volume_revision_preserves_approved_version_and_scope(client, monkeypatch, four_steps):
    requirements = [
        {"id": "FR-1", "text": "Register bookings.", "priority": "must", "source_item_ids": ["REQ-1"]},
        {"id": "FR-2", "text": "Cancel bookings.", "priority": "must", "source_item_ids": ["REQ-2"]},
    ]
    assumptions = [
        {"id": "A-1", "text": "Assume 100 users.", "requires_approval": True, "source_item_ids": ["SOQ-1"]},
        {"id": "A-2", "text": "Use a web browser.", "requires_approval": True, "source_item_ids": ["REQ-1"]},
    ]
    exclusions = [
        {"id": "OOS-1", "text": "Native mobile app is excluded.", "source_item_ids": ["EXC-1"],
         "source_quotes": ["No native mobile app."]},
    ]
    initial = {
        "status": "ready", "functional_requirements": requirements, "non_functional_requirements": [],
        "assumptions": assumptions, "out_of_scope": exclusions,
        "open_questions": [{"id": "SOQ-1", "text": "What is the expected number of users?", "blocking": False}],
    }
    revised = {
        **initial, "functional_requirements": requirements[:1],
        "assumptions": [{**assumptions[0], "text": "Plan for 500 users."}],
        "out_of_scope": [], "open_questions": [],
    }

    def agent(name, content):
        if name == "scope-requirements-agent":
            return revised if content.get("revision_context") else initial
        if name == "estimation-agent":
            return {"tasks": []}
        return {}

    def propose(result, customer, project, version):
        proposal = approval_result()["proposal"]
        proposal["draft"].update(version=version, valid_until="2999-01-01")
        result.update(status="awaiting_approval", proposal=proposal, financial=approval_result()["financial"],
                      risk_quality=approval_result()["risk_quality"])

    monkeypatch.setattr(orchestrator, "call_agent", agent)
    monkeypatch.setattr(orchestrator, "_propose", propose)
    monkeypatch.setattr(api, "run_chain", orchestrator.run_chain)
    source_id = start(client, transcript="Synthetic booking meeting", customer_name="Example", project_name="Demo").json()["run_id"]
    source = client.get(f"/runs/{source_id}").json()
    [question] = source["clarifications"]
    assert client.post(f"/runs/{source_id}/approval", json={"decision": "approve", "by": "Test owner"}).status_code == 200
    approved_file = api.RUNS / "approvals" / source_id / "approved.md"
    original_document = approved_file.read_bytes()

    response = client.post(
        f"/runs/{source_id}/retry",
        json={"answers": [{"clarification_id": question["id"], "answer": "500 users", "complete": True}]},
    )
    assert response.status_code == 202
    child_id = response.json()["run_id"]
    child = client.get(f"/runs/{child_id}").json()
    assert child["result"]["scope_requirements"]["functional_requirements"] == requirements
    assert child["result"]["scope_requirements"]["assumptions"] == [
        {**assumptions[0], "text": "Plan for 500 users."}, assumptions[1],
    ]
    assert child["result"]["scope_requirements"]["out_of_scope"] == exclusions
    assert child["approval_status"] == "awaiting_approval"
    assert not (api.RUNS / "approvals" / child_id / "approved.md").exists()
    assert approved_file.read_bytes() == original_document
    assert client.get(f"/runs/{source_id}/proposal").json()["approved"] is True
    assert client.get(f"/runs/{source_id}").json()["result"]["scope_requirements"] == initial


def test_reopening_resolved_clarification_requires_evidence_and_keeps_reason(client):
    source_id = start(client, transcript="Synthetic source").json()["run_id"]
    source_state = api._load(source_id)
    records, _ = api.clarifications.reconcile_revision(
        source_id,
        source_id,
        0,
        [],
        [],
        [{"origin": "scope", "id": "OQ-1", "text": "Which external systems are required?", "blocking": True}],
        at=api.datetime.fromisoformat(source_state["created_at"]),
    )
    issue_id = records[0]["id"]
    records = api.clarifications.transition(
        records,
        issue_id,
        "resolved",
        reason="Customer confirmed no integrations.",
        at=api.datetime.fromisoformat(source_state["created_at"]),
    )
    source_state["clarifications"] = records
    api._save(source_state)

    rejected = client.post(
        f"/runs/{source_id}/retry",
        json={"reopenings": [{"clarification_id": issue_id, "reason": "Recheck"}]},
    )
    assert rejected.status_code == 409

    accepted = client.post(
        f"/runs/{source_id}/retry",
        json={
            "reopenings": [{
                "clarification_id": issue_id,
                "reason": "Customer mentioned a new billing system.",
                "evidence": "Synthetic meeting note",
            }],
            "answers": [{
                "clarification_id": issue_id,
                "answer": "The new billing system is system X.",
                "complete": False,
            }],
        },
    )
    assert accepted.status_code == 202
    child = client.get(f"/runs/{accepted.json()['run_id']}").json()
    [reopened] = child["clarifications"]
    assert reopened["status"] == "reopened"
    assert reopened["reopening_justification"] == "Customer mentioned a new billing system."
    assert reopened["customer_answer"] == "The new billing system is system X."
    assert reopened["events"][-1]["run_id"] == child["id"]


def test_deferral_is_a_reasoned_unresolved_lifecycle_action(client):
    source_id = start(client, transcript="Synthetic source").json()["run_id"]
    source_state = api._load(source_id)
    records, _ = api.clarifications.reconcile_revision(
        source_id,
        source_id,
        0,
        [],
        [],
        [{"origin": "scope", "id": "OQ-1", "text": "What is the approved budget?", "blocking": False}],
        at=api.datetime.fromisoformat(source_state["created_at"]),
    )
    issue_id = records[0]["id"]
    source_state["clarifications"] = records
    api._save(source_state)

    response = client.post(
        f"/runs/{source_id}/retry",
        json={"deferrals": [{"clarification_id": issue_id, "reason": "Awaiting a customer decision."}]},
    )
    assert response.status_code == 202
    child = client.get(f"/runs/{response.json()['run_id']}").json()
    [deferred] = child["clarifications"]
    assert deferred["status"] == "deferred"
    assert deferred["events"][-1]["agent"] == "Owner"
    assert deferred["events"][-1]["reason"] == "Awaiting a customer decision."


def test_failed_rerun_does_not_supersede_existing_proposal(client, monkeypatch):
    first_id = start(client).json()["run_id"]

    def broken(*args, **kwargs):
        raise RuntimeError("replacement unavailable")

    monkeypatch.setattr(api, "run_chain", broken)
    second_id = client.post(f"/runs/{first_id}/retry", json={"transcript": "revised"}).json()["run_id"]

    assert client.get(f"/runs/{first_id}/proposal").json()["status"] == "awaiting_approval"
    failed = client.get(f"/runs/{second_id}").json()
    assert failed["status"] == "failed"
    assert failed["supersedes_run_id"] is None


def test_blocked_rerun_does_not_supersede_existing_proposal(client, monkeypatch):
    first_id = start(client).json()["run_id"]

    def blocked(*args, **kwargs):
        return {
            "run_id": kwargs["run_id"],
            "status": "blocked",
            "blocking_reasons": ["Missing critical scope information."],
        }

    monkeypatch.setattr(api, "run_chain", blocked)
    second_id = client.post(f"/runs/{first_id}/retry", json={"transcript": "revised"}).json()["run_id"]

    assert client.get(f"/runs/{first_id}/proposal").json()["status"] == "awaiting_approval"
    assert client.get(f"/runs/{second_id}").json()["status"] == "blocked"
    assert client.get(f"/runs/{second_id}").json()["supersedes_run_id"] is None


def test_replacement_preserves_approved_proposal_and_contract_api(client, monkeypatch, tmp_path):
    first_id = start(client).json()["run_id"]
    approved = client.post(f"/runs/{first_id}/approval", json={"decision": "approve", "by": "Ivo"})
    assert approved.status_code == 200
    old_document = (api.RUNS / "approvals" / first_id / "approved.md").read_text()

    second_id = client.post(
        f"/runs/{first_id}/retry",
        json={"transcript": "revised meeting"},
    ).json()["run_id"]

    historical = client.get(f"/runs/{first_id}/proposal").json()
    assert historical["status"] == "approved"
    assert historical["approved"] is True
    assert historical["document"] == old_document
    contract = tmp_path / "contract.md"
    contract.write_text("contract draft")
    monkeypatch.setattr(api, "create_contract", lambda *args: contract)
    assert client.post(f"/runs/{first_id}/contract", json={}).status_code == 200
    assert client.get(f"/runs/{second_id}").json()["supersedes_run_id"] is None


def test_create_idempotency_reuses_durable_run_and_rejects_changed_payload(client, monkeypatch):
    calls = []
    real_chain = api.run_chain

    def counted(*args, **kwargs):
        calls.append(args[0])
        return real_chain(*args, **kwargs)

    monkeypatch.setattr(api, "run_chain", counted)
    key = "123e4567-e89b-12d3-a456-426614174000"
    headers = {"Idempotency-Key": key}
    payload = {"transcript": "Durable draft", "customer_name": "C", "project_name": "P"}

    first = client.post("/runs", data=payload, headers=headers)
    repeated = client.post("/runs", data=payload, headers=headers)
    conflict = client.post("/runs", data={**payload, "transcript": "Changed draft"}, headers=headers)

    assert first.status_code == repeated.status_code == 202
    assert first.json() == repeated.json()
    assert conflict.status_code == 409
    assert client.get(f"/runs/{first.json()['run_id']}").json()["transcript"] == payload["transcript"]
    assert len(calls) == 1
    assert len(client.get("/runs").json()) == 1


def test_retry_idempotency_replays_after_completion_and_rejects_changed_payload(client, monkeypatch):
    calls = []
    real_chain = api.run_chain

    def counted(*args, **kwargs):
        calls.append(args[0])
        return real_chain(*args, **kwargs)

    monkeypatch.setattr(api, "run_chain", counted)
    key = "123e4567-e89b-12d3-a456-426614174002"
    headers = {"Idempotency-Key": key}
    source_id = client.post("/runs", data={"transcript": "source meeting"}, headers=headers).json()["run_id"]
    body = {"transcript": "  corrected\n\n meeting  "}

    first = client.post(f"/runs/{source_id}/retry", json=body, headers=headers)
    # TestClient has already executed the BackgroundTask: this models a lost
    # response followed by replay after the first child run has completed.
    replay = client.post(f"/runs/{source_id}/retry", json=body, headers=headers)
    conflict = client.post(
        f"/runs/{source_id}/retry",
        json={"transcript": "different"},
        headers=headers,
    )
    other_source_id = start(client, transcript="another source").json()["run_id"]
    wrong_source = client.post(
        f"/runs/{other_source_id}/retry",
        json=body,
        headers=headers,
    )

    assert first.status_code == replay.status_code == 202
    assert first.json() == replay.json()
    assert conflict.status_code == 409
    assert wrong_source.status_code == 409
    child_id = first.json()["run_id"]
    child = client.get(f"/runs/{child_id}").json()
    assert child["transcript"] == "corrected\n\n meeting"
    assert child["parent_run_id"] == source_id
    assert child["lineage_id"] == source_id
    assert len(calls) == 3  # two source runs plus one retry only


def test_retry_idempotency_treats_omitted_body_and_same_effective_transcript_as_equal(client, monkeypatch):
    def failed(*args, **kwargs):
        raise RuntimeError("initial submission failed")

    monkeypatch.setattr(api, "run_chain", failed)
    source_id = start(client, transcript="same transcript").json()["run_id"]
    monkeypatch.setattr(api, "run_chain", lambda transcript, run_id, **kwargs: approval_result(run_id=run_id))
    headers = {"Idempotency-Key": "123e4567-e89b-12d3-a456-426614174003"}

    omitted = client.post(f"/runs/{source_id}/retry", headers=headers)
    explicit = client.post(
        f"/runs/{source_id}/retry",
        json={"transcript": "same transcript"},
        headers=headers,
    )

    assert omitted.status_code == explicit.status_code == 202
    assert omitted.json() == explicit.json()


def test_idempotency_key_must_be_a_canonical_lowercase_uuid(client):
    invalid = client.post(
        "/runs",
        data={"transcript": "meeting"},
        headers={"Idempotency-Key": "123E4567-E89B-12D3-A456-426614174000"},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"] == "Idempotency-Key must be a lowercase UUID"


def test_audio_idempotency_cleans_duplicate_and_conflicting_uploads(client, monkeypatch, tmp_path):
    folders = []

    def make_upload_folder():
        path = tmp_path / f"upload-{len(folders)}"
        path.mkdir()
        folders.append(path)
        return str(path)

    monkeypatch.setattr(api.tempfile, "mkdtemp", make_upload_folder)
    transcribed = []

    def fake_transcribe(path):
        transcribed.append(path.read_bytes())
        return {"duration_ms": 100, "segments": [{"speaker": "Speaker 1", "start_ms": 0, "text": "Hello"}]}

    monkeypatch.setattr(api, "transcribe", fake_transcribe)
    key = "123e4567-e89b-12d3-a456-426614174001"
    headers = {"Idempotency-Key": key}
    fields = {"customer_name": "C", "project_name": "P"}

    first = client.post("/runs", data=fields, files={"audio": ("meeting.wav", b"RIFF-one")}, headers=headers)
    duplicate = client.post("/runs", data=fields, files={"audio": ("meeting.wav", b"RIFF-one")}, headers=headers)
    conflict = client.post("/runs", data=fields, files={"audio": ("meeting.wav", b"RIFF-two")}, headers=headers)

    assert first.status_code == duplicate.status_code == 202
    assert first.json() == duplicate.json()
    assert conflict.status_code == 409
    assert transcribed == [b"RIFF-one"]
    assert folders and all(not folder.exists() for folder in folders)


def test_idempotency_file_lock_is_shared_across_processes(client):
    context = multiprocessing.get_context("fork")
    key_hash = "a" * 64
    lock_path = api.RUNS / "api" / "idempotency" / f"{key_hash}.lock"
    entered, release = context.Event(), context.Event()
    process = context.Process(target=_hold_file_lock, args=(str(lock_path), entered, release))
    process.start()
    try:
        assert entered.wait(5)
        assert api._try_acquire_file_lock(lock_path) is None
    finally:
        release.set()
        process.join(5)
    assert process.exitcode == 0
    descriptor = api._try_acquire_file_lock(lock_path)
    assert descriptor is not None
    api._release_file_lock(descriptor)


def test_lifespan_does_not_fail_run_owned_by_another_live_worker(client):
    context = multiprocessing.get_context("fork")
    run_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    lineage_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    api._save(
        {
            "id": run_id,
            "lineage_id": lineage_id,
            "status": "running",
            "created_at": "2026-12-13T00:00:00+00:00",
            "steps": [],
            "result": None,
            "error": None,
            "input": {"transcript": "still running"},
        }
    )
    entered, release = context.Event(), context.Event()
    process = context.Process(
        target=_hold_file_lock,
        args=(str(api._lineage_lock(lineage_id)), entered, release),
    )
    process.start()
    try:
        assert entered.wait(5)
        with TestClient(api.app, headers={"X-API-Key": "test-key"}) as startup_client:
            assert startup_client.get("/health").status_code == 200
        assert api._load(run_id)["status"] == "running"
    finally:
        release.set()
        process.join(5)
    assert process.exitcode == 0


@pytest.mark.parametrize("marker", ["", "not-a-uuid"])
def test_lifespan_recovers_queued_run_with_stale_lock_file(client, marker):
    run_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    lineage_id = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    api._save(
        {
            "id": run_id,
            "lineage_id": lineage_id,
            "status": "queued",
            "created_at": "2026-12-13T00:00:00+00:00",
            "steps": [],
            "result": None,
            "error": None,
            "input": {"transcript": "interrupted"},
        }
    )
    lock_path = api._lineage_lock(lineage_id)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(marker)  # Persistent lock files need no marker contents.

    with TestClient(api.app, headers={"X-API-Key": "test-key"}) as startup_client:
        assert startup_client.get("/health").status_code == 200
    assert api._load(run_id)["status"] == "failed"
    descriptor = api._try_acquire_file_lock(lock_path)
    assert descriptor is not None
    api._release_file_lock(descriptor)


@pytest.mark.parametrize("crash_point", ["before_request", "after_request"])
def test_lifespan_restores_durable_completed_proposal_after_interruption(client, monkeypatch, crash_point):
    lineage_id = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
    parent_run_id = None
    lineage_sequence = 1
    if crash_point == "before_request":
        parent_run_id = "ffffffff-ffff-4fff-8fff-ffffffffffff"
        lineage_sequence = 2
        previous = approval_result(run_id=parent_run_id)
        previous["lineage_id"] = lineage_id
        previous["lineage_sequence"] = 1
        approvals.create_request(api.RUNS / "approvals", previous)
        api._save({
            "id": parent_run_id,
            "lineage_id": lineage_id,
            "lineage_sequence": 1,
            "parent_run_id": None,
            "created_at": "2026-12-12T00:00:00+00:00",
            "status": "awaiting_approval",
            "input": {"transcript": "previous meeting"},
            "result": previous,
            "steps": [],
        })

    run_id = "99999999-9999-4999-8999-999999999999"
    options = {
        "market": "ES-IT",
        "start_date": None,
        "customer_name": "C",
        "project_name": "P",
    }

    def finished_chain(transcript, run_id, proposal_version, **kwargs):
        result = approval_result(run_id=run_id)
        result["proposal"]["draft"]["version"] = proposal_version
        return result

    monkeypatch.setattr(api, "run_chain", finished_chain)
    state = {
        "id": run_id,
        "lineage_id": lineage_id,
        "lineage_sequence": lineage_sequence,
        "parent_run_id": parent_run_id,
        "supersedes_run_id": None,
        "status": "queued",
        "created_at": "2026-12-13T00:00:00+00:00",
        "steps": [],
        "result": None,
        "error": None,
        "input": {"transcript": "recovered meeting", **options},
    }
    api._save(state)
    lock_fd = api._acquire_lineage(lineage_id)

    if crash_point == "before_request":
        real_create = approvals.create_request
        monkeypatch.setattr(
            approvals,
            "create_request",
            lambda *args, **kwargs: (_ for _ in ()).throw(SystemExit("simulated crash")),
        )
        with pytest.raises(SystemExit):
            api._execute(state, "recovered meeting", None, options, lock_fd)
        monkeypatch.setattr(approvals, "create_request", real_create)
    else:
        real_save = api._save

        def fail_final_status_save(current):
            if current["id"] == run_id and current["status"] == "awaiting_approval":
                raise SystemExit("simulated crash after approval request")
            real_save(current)

        monkeypatch.setattr(api, "_save", fail_final_status_save)
        with pytest.raises(SystemExit):
            api._execute(state, "recovered meeting", None, options, lock_fd)
        monkeypatch.setattr(api, "_save", real_save)

    with TestClient(api.app, headers={"X-API-Key": "test-key"}) as startup_client:
        assert startup_client.get("/health").status_code == 200

    recovered = api._load(run_id)
    request = approvals.find_request(api.RUNS / "approvals", run_id)
    assert recovered["status"] == "awaiting_approval"
    assert recovered["result"]["proposal"]["status"] == "draft"
    assert request["status"] == "awaiting_approval"
    if parent_run_id:
        assert approvals.find_request(api.RUNS / "approvals", parent_run_id)["status"] == "superseded"
        assert request["supersedes_run_id"] == parent_run_id
    else:
        assert request["supersedes_run_id"] is None


def test_blocking_issue_locations_require_exact_transcript_match_and_use_utf16_offsets(client, monkeypatch):
    def blocked(transcript, run_id, **kwargs):
        return {
            "run_id": run_id,
            "status": "blocked",
            "blocking_reasons": ["Proposal: forbidden wording: 'cost'"],
            "proposal": {
                "status": "blocked",
                "problems": ["forbidden wording: 'cost'", "forbidden wording: 'cost'", "price mismatch"],
            },
        }

    monkeypatch.setattr(api, "run_chain", blocked)
    run_id = start(client, transcript="😀 cost").json()["run_id"]
    issues = client.get(f"/runs/{run_id}").json()["result"]["blocking_issues"]

    assert issues == [
        {
            "code": "proposal_wording_match",
            "source": "Proposal",
            "message": (
                "This exact phrase also appears in the transcript. It is a possible textual location, "
                "not evidence that the transcript caused the proposal check to fail."
            ),
            "occurrences": [{"start_utf16": 3, "end_utf16": 7, "text": "cost"}],
        }
    ]


def test_blocking_issue_locations_respect_word_boundaries(client, monkeypatch):
    def blocked(transcript, run_id, **kwargs):
        return {
            "run_id": run_id,
            "status": "blocked",
            "blocking_reasons": ["Proposal: forbidden wording: 'risk'"],
            "proposal": {
                "status": "blocked",
                "problems": ["forbidden wording: 'risk'"],
            },
        }

    monkeypatch.setattr(api, "run_chain", blocked)
    run_id = start(client, transcript="historiske risk management").json()["run_id"]
    issues = client.get(f"/runs/{run_id}").json()["result"]["blocking_issues"]

    assert issues[0]["occurrences"] == [{"start_utf16": 11, "end_utf16": 15, "text": "risk"}]


def test_blocking_issues_omit_nonmatching_or_nonwording_findings(client, monkeypatch):
    def blocked(transcript, run_id, **kwargs):
        return {
            "run_id": run_id,
            "status": "blocked",
            "blocking_reasons": ["Proposal: a validation issue"],
            "proposal": {
                "status": "blocked",
                "problems": ["forbidden wording: 'cost'", "price mismatch"],
            },
        }

    monkeypatch.setattr(api, "run_chain", blocked)
    run_id = start(client, transcript="meeting notes without the phrase").json()["run_id"]

    assert "blocking_issues" not in client.get(f"/runs/{run_id}").json()["result"]


def test_an_active_lineage_rejects_a_second_queued_run(client):
    lineage_id = "11111111-1111-4111-8111-111111111111"
    first_lock = api._acquire_lineage(lineage_id)
    try:
        with pytest.raises(HTTPException) as caught:
            api._acquire_lineage(lineage_id)
        assert caught.value.status_code == 409
    finally:
        api._release_file_lock(first_lock)


def test_bad_input_and_foreign_callers_are_refused(client):
    assert client.post("/runs", data={}).status_code == 422
    assert start(client, transcript="x", market="XX").status_code == 422
    assert client.get("/runs/../secrets").status_code == 404
    assert client.get("/runs/not-an-id").status_code == 404
    assert client.post("/runs", data={"transcript": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 400


def test_a_failed_run_reports_a_safe_error(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("secret endpoint in message")

    monkeypatch.setattr(api, "run_chain", broken)
    state = client.get(f"/runs/{start(client).json()['run_id']}").json()

    assert state["status"] == "failed" and "secret" not in state["error"]
    assert client.post(f"/runs/{state['id']}/retry").status_code == 202


def test_a_failed_run_can_be_retried_with_a_corrected_transcript(client, monkeypatch):
    seen = []

    def broken(transcript, **kwargs):
        seen.append(transcript)
        raise RuntimeError("boom")

    monkeypatch.setattr(api, "run_chain", broken)
    first = client.get(f"/runs/{start(client, transcript='original').json()['run_id']}").json()
    assert first["transcript"] == "original"

    retried = client.post(f"/runs/{first['id']}/retry", json={"transcript": "  corrected  "}).json()["run_id"]

    assert seen == ["original", "corrected"]
    assert client.get(f"/runs/{retried}").json()["transcript"] == "corrected"
    assert retried != first["id"]
    assert client.post(f"/runs/{first['id']}/retry", json={"transcript": "  "}).status_code == 409


def test_a_finished_run_can_be_run_again_only_with_a_changed_transcript(client):
    run_id = start(client).json()["run_id"]

    assert client.post(f"/runs/{run_id}/retry").status_code == 409
    again = client.post(f"/runs/{run_id}/retry", json={"transcript": "meeting\n\nAnswers"})
    assert again.status_code == 202
    assert client.get(f"/runs/{again.json()['run_id']}").json()["transcript"] == "meeting\n\nAnswers"

def test_audio_is_transcribed_and_not_kept(client, monkeypatch):
    seen = {}

    def fake(path):
        seen["path"] = path
        return {"duration_ms": 900, "segments": [{"speaker": "Speaker 1", "start_ms": 0, "text": "Hello"}]}

    monkeypatch.delenv("RECORDINGS_BLOB_ENABLED", raising=False)
    monkeypatch.setattr(api, "transcribe", fake)
    reply = client.post("/transcriptions", files={"audio": ("meeting.wav", b"RIFF")})

    assert reply.json() == {"transcript": "[00:00] Speaker 1: Hello", "duration_ms": 900, "recording": None}
    assert not seen["path"].exists()


def test_audio_is_stored_in_blob_before_transcription_when_enabled(client, monkeypatch):
    stored = []

    def fake_store(path):
        stored.append(path.read_bytes())
        return "2026/12/17/abc.audio"

    def fake(path):
        assert path.exists()
        return {"duration_ms": 900, "segments": [{"speaker": "Speaker 1", "start_ms": 0, "text": "Hello"}]}

    monkeypatch.setenv("RECORDINGS_BLOB_ENABLED", "true")
    monkeypatch.setattr(recording_store, "store", fake_store)
    monkeypatch.setattr(api, "transcribe", fake)
    reply = client.post("/transcriptions", files={"audio": ("meeting.wav", b"RIFF")})

    assert reply.status_code == 200
    assert reply.json()["recording"] == "2026/12/17/abc.audio"
    assert stored == [b"RIFF"]


class BusyService:
    def __init__(self, error):
        self.error = error

    def report(self, runs):
        return {"generated_at": "now", "overall_status": "unknown", "checks": []}

    def deep(self, runs):
        raise self.error


def test_diagnostics_need_the_key_and_health_stays_public(client, monkeypatch):
    anonymous = TestClient(api.app)
    assert anonymous.get("/health").json() == {"status": "ok"}
    assert anonymous.get("/diagnostics").status_code == 401
    assert anonymous.post("/diagnostics/deep").status_code == 401
    assert anonymous.get("/diagnostics", headers={"X-API-Key": "wrong"}).status_code == 401

    monkeypatch.setattr(diagnostics, "service", BusyService(None))
    assert client.get("/diagnostics").status_code == 200
    assert client.get("/diagnostics/deep").status_code == 405  # only POST exists


def test_deep_diagnostics_refuses_overlap_and_too_frequent_runs(client, monkeypatch):
    monkeypatch.setattr(diagnostics, "service", BusyService(diagnostics.DiagnosticsBusy()))
    busy = client.post("/diagnostics/deep")
    assert busy.status_code == 409

    monkeypatch.setattr(diagnostics, "service", BusyService(diagnostics.DiagnosticsRateLimited(42)))
    limited = client.post("/diagnostics/deep")
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "42"
    assert "secret" not in limited.text


def test_visibility_changes_preserve_run_and_proposal(client):
    run_id = start(client).json()["run_id"]
    proposal = client.get(f"/runs/{run_id}/proposal").json()
    assert client.get("/runs").json()[0]["visibility"] == "active"
    for folder in ("archived", "trash", "active"):
        response = client.post(f"/runs/{run_id}/visibility", json={"visibility": folder})
        assert response.status_code == 200
        assert client.get("/runs").json()[0]["visibility"] == folder
        assert client.get(f"/runs/{run_id}/proposal").json() == proposal


def _saved_wording_block(client, monkeypatch, *, summary=None, blocker=None, expired=False, rebuild_scope=None):
    from datetime import datetime, timedelta, timezone
    from test_proposal import PRICING, draft
    from scopepilot.proposal import build_dto

    reason = blocker or "unsupported functional wording: 'costs'"
    scope = {
        "functional_requirements": [
            {"id": "FR-1", "text": "Configure cost management and calculate target margins."},
        ],
        "assumptions": [],
    }
    if rebuild_scope is not None:
        scope = rebuild_scope

    def blocked_chain(transcript, run_id, **options):
        day = datetime.now(timezone.utc).date()
        quote_date = day - timedelta(days=60) if expired else day
        basis = build_dto(scope, None, PRICING, project_name="Synthetic portal",
                          customer_name="Example buyer", today=quote_date)
        result = {
            "run_id": run_id, "status": "blocked", "scope_requirements": scope,
            "financial": {"pricing": PRICING, "assessment": {}}, "risk_quality": {"findings": []},
            "proposal": {"status": "blocked", "problems": [reason], "draft": draft(
                summary=summary or "Monitor project finances using estimated effort, costs, sales prices and margins.",
                valid_until=basis["valid_until"],
            )},
            "blocking_reasons": [f"Proposal: {reason}"],
        }
        if rebuild_scope is not None:
            result.update(estimation={"tasks": [{"requirement_ids": ["FR-1"], "hours": 40}]},
                          resource_plan={"timeline": {}})
        return result

    monkeypatch.setattr(api, "run_chain", blocked_chain)
    run_id = start(client, customer_name="Example buyer", project_name="Synthetic portal", transcript="Synthetic notes").json()["run_id"]
    monkeypatch.setattr(api, "run_chain", lambda *args, **kwargs: pytest.fail("Rechecking must not call any agent"))
    return run_id


def test_recheck_saved_proposal_creates_only_one_unapproved_revision(client, monkeypatch):
    src = _saved_wording_block(client, monkeypatch)
    assert client.get(f"/runs/{src}").json()["can_revalidate_proposal"]
    original = api._state_file(src).read_bytes()
    url = f"/runs/{src}/revalidate-proposal"
    assert TestClient(api.app).post(url).status_code == 401
    r = client.post(url)
    assert r.status_code == 200, r.text
    assert client.post(url).json() == r.json()
    recovered = r.json()["run_id"]
    assert recovered != src
    assert api._state_file(src).read_bytes() == original
    state = client.get(f"/runs/{recovered}").json()
    assert state["status"] == "awaiting_approval"
    assert state["parent_run_id"] == src and state["lineage_id"] == src
    assert state["execution_metrics"]["executed"] == 0
    assert not state["result"]["blocking_reasons"]
    proposal = client.get(f"/runs/{recovered}/proposal").json()
    assert proposal["approved"] is False and "4048.50" in proposal["document"]
    assert "internal margins" not in proposal["document"]
    assert not (api.RUNS / "approvals" / recovered / "approved.md").exists()


def test_rebuild_first_proposal_reuses_the_estimate_and_can_make_a_test_contract(client, monkeypatch):
    scope = {"functional_requirements": [{"id": "FR-1", "text": "Register project details and show an internal cost overview with traceability."}],
             "out_of_scope": [{"text": "No internal cost distribution between projects included in this delivery."}]}
    src = _saved_wording_block(client, monkeypatch, blocker="forbidden wording: 'internal cost'",
                              summary="Our internal cost is EUR 8000.", rebuild_scope=scope)
    path = api._state_file(src)
    raw = path.read_bytes()
    snapshot = client.get(f"/runs/{src}").json()
    assert snapshot["can_rebuild_public_proposal"] and not snapshot["can_rebuild_scope_proposal"]

    url = f"/runs/{src}/revalidate-proposal"
    response = client.post(url)
    assert response.status_code == 200, response.text
    recovered = response.json()["run_id"]
    assert client.post(url).json() == response.json()
    assert path.read_bytes() == raw
    recovered_state = client.get(f"/runs/{recovered}").json()
    assert recovered_state["result"]["estimation"] == snapshot["result"]["estimation"]
    assert recovered_state["result"]["financial"] == snapshot["result"]["financial"]
    assert recovered_state["execution_metrics"]["executed"] == 0
    proposal = client.get(f"/runs/{recovered}/proposal").json()
    assert proposal["approved"] is False and "restricted financial overview" in proposal["document"]
    assert "8000" not in proposal["document"]
    assert client.post(f"/runs/{recovered}/contract", json={}).status_code == 409

    approved = client.post(f"/runs/{recovered}/approval", json={"decision": "approve", "by": "Test owner"})
    assert approved.status_code == 200, approved.text
    contract = client.post(f"/runs/{recovered}/contract", json={"customer_org_no": "000000000",
                                                             "customer_address": "Synthetic Test Street"})
    assert contract.status_code == 200, contract.text
    saved = contract.json()["document"]
    assert "EUR" in saved and "4048.50" in saved
    assert "Synthetic Test Street" in saved and "8000" not in saved
    assert client.get(f"/runs/{recovered}/contract").json()["document"] == saved


def test_first_proposal_rebuild_still_rejects_private_data_in_saved_scope(client, monkeypatch):
    scope = {"functional_requirements": [{"id": "FR-1", "text": "Our internal cost is NOK 8000."}]}
    src = _saved_wording_block(client, monkeypatch, blocker="forbidden wording: 'internal cost'", rebuild_scope=scope)
    assert client.post(f"/runs/{src}/revalidate-proposal").status_code == 409
    assert approvals.list_requests(api.RUNS / "approvals") == []


@pytest.mark.parametrize("options", [
    {"summary": "Our internal margins are 31%."},
    {"blocker": "an employee name"},
    {"expired": True},
])
def test_recheck_refuses_invalid_disclosures_other_blockers_and_expired_drafts(client, monkeypatch, options):
    src = _saved_wording_block(client, monkeypatch, **options)
    path = api._state_file(src)
    original = path.read_bytes()
    assert client.post(f"/runs/{src}/revalidate-proposal").status_code == 409
    assert list(path.parent.glob("*.json")) == [path]
    assert path.read_bytes() == original
    assert approvals.list_requests(api.RUNS / "approvals") == []


def test_recheck_will_not_override_existing_approval_history(client, monkeypatch):
    src = _saved_wording_block(client, monkeypatch)
    approvals.create_request(api.RUNS / "approvals", approval_result(run_id="other", lineage_id=src))
    assert client.post(f"/runs/{src}/revalidate-proposal").status_code == 409
    assert approvals.find_request(api.RUNS / "approvals", "other")["status"] == "awaiting_approval"


def test_retrying_an_interrupted_recheck_reuses_the_saved_revision(client, monkeypatch):
    src = _saved_wording_block(client, monkeypatch)
    ensure = approvals.ensure_request
    def interrupted(*args, **kwargs):
        raise OSError("simulated failure")
    monkeypatch.setattr(approvals, "ensure_request", interrupted)
    assert client.post(f"/runs/{src}/revalidate-proposal").status_code == 503
    monkeypatch.setattr(approvals, "ensure_request", ensure)
    new = client.post(f"/runs/{src}/revalidate-proposal").json()["run_id"]
    assert client.get(f"/runs/{new}").json()["status"] == "awaiting_approval"
    assert len(list((api.RUNS / "api").glob("*.json"))) == 2


def test_open_saved_contract_is_read_only_and_requires_unchanged_approval(client):
    run_id = start(client).json()["run_id"]
    url = f"/runs/{run_id}/contract"
    assert TestClient(api.app).get(url).status_code == 401
    assert client.get(url).status_code == 409
    assert client.post(f"/runs/{run_id}/approval", json={"decision": "approve", "by": "Test owner"}).status_code == 200
    folder = api.RUNS / "approvals" / run_id
    path = folder / "contract-draft.md"
    assert client.get(url).json() == {"document": None}
    assert client.get(f"/runs/{run_id}").json()["has_contract_draft"] is False
    assert not path.exists()

    document = "# Unsigned test contract\n\nSynthetic Test Street"
    path.write_text(document, encoding="utf-8")
    before = path.stat().st_mtime_ns
    assert client.get(url).json() == {"document": document}
    assert path.stat().st_mtime_ns == before
    assert client.get(f"/runs/{run_id}").json()["has_contract_draft"] is True
    assert client.get("/runs").json()[0]["has_contract_draft"] is True
    (folder / "approved.md").write_text("Different proposal", encoding="utf-8")
    assert client.get(url).status_code == 409


def _proposal_for_editorial_revision(client, monkeypatch, *, approve=True):
    from datetime import datetime, timezone
    from test_proposal import PRICING, SCOPE, build_dto, check_draft, draft

    def make_chain(transcript, run_id, **options):
        day = datetime.now(timezone.utc).date()
        basis = build_dto(SCOPE, None, PRICING, project_name="Synthetic portal",
                          customer_name="Example buyer", today=day)
        original = draft(summary="The portal connects to Resent and Postgres SQL.")
        document, errors = check_draft(original, basis, PRICING)
        assert not errors
        return {
            "run_id": run_id, "status": "awaiting_approval", "scope_requirements": SCOPE,
            "financial": {"pricing": PRICING, "assessment": {}}, "risk_quality": {"findings": []},
            "proposal": {"status": "draft", "document": document, "draft": original, "dto": basis},
            "blocking_reasons": [],
        }

    monkeypatch.setattr(api, "run_chain", make_chain)
    rid = start(client, transcript="Synthetic notes", project_name="Synthetic portal", customer_name="Example buyer").json()["run_id"]
    if approve:
        assert client.post(f"/runs/{rid}/approval", json={"decision": "approve", "by": "Test owner"}).status_code == 200
    monkeypatch.setattr(api, "run_chain", lambda *args, **kwargs: pytest.fail("Editorial revisions must not call the chain"))
    return rid


def test_editorial_preview_and_save_preserve_the_approved_proposal_and_terms(client, monkeypatch):
    rid = _proposal_for_editorial_revision(client, monkeypatch)
    base = f"/runs/{rid}"
    approved = (api.RUNS / "approvals" / rid / "approved.md")
    original = approved.read_bytes()
    preview = client.post(base + "/proposal-revision-preview", json={"terms": ["Resent"]}).json()
    (change,) = preview["changes"]
    assert "Resend" in change["after"] and "Postgres SQL" in change["after"]
    assert approved.read_bytes() == original
    assert len(list((api.RUNS / "api").glob("*.json"))) == 1
    save = {"terms": ["Resent"], "preview_id": preview["preview_id"]}
    assert client.post(base + "/proposal-revision", json={**save, "terms": ["Postgres SQL"]}).status_code == 409
    assert client.post(base + "/proposal-revision", json={**save, "terms": ["Add automatic sending"]}).status_code == 422
    response = client.post(base + "/proposal-revision", json=save)
    assert response.status_code == 200, response.text
    child = response.json()["run_id"]
    assert client.post(base + "/proposal-revision", json=save).json()["run_id"] == child
    result = client.get(f"/runs/{child}").json()
    proposal = client.get(f"/runs/{child}/proposal").json()
    old = client.get(base + "/proposal").json()
    assert result["execution_metrics"]["executed"] == 0
    assert proposal["status"] == "awaiting_approval" and proposal["version"] == "2"
    assert "Resend" in proposal["document"] and "4048.50" in proposal["document"]
    assert approved.read_bytes() == original and old["approved"] is True
    assert proposal["valid_until"] == old["valid_until"]
    assert not (api.RUNS / "approvals" / child / "approved.md").exists()


def test_discussion_receives_no_transcript_or_internal_financial_basis_and_cannot_write(client, monkeypatch):
    rid = _proposal_for_editorial_revision(client, monkeypatch)
    original = api._state_file(rid).read_bytes()

    def model(context, messages):
        assert set(context) == {"requirements", "exclusions", "assumptions", "summary", "deliverables"}
        assert "Synthetic notes" not in str(context) and "total_cost" not in str(context)
        assert messages[-1]["role"] == "user"
        return "scope", "Review scope and pricing before promising automated delivery."

    monkeypatch.setattr(api, "discuss_proposal", model)
    url = f"/runs/{rid}/proposal-discussion"
    assert TestClient(api.app).post(url, json={"messages": []}).status_code == 401
    response = client.post(url, json={"messages": [{"role": "user", "text": "Add automated delivery"}]})
    assert response.json()["impact"] == "scope"
    assert api._state_file(rid).read_bytes() == original
    assert len(list((api.RUNS / "api").glob("*.json"))) == 1


def test_checklist_uses_only_currently_valid_approved_document(client, monkeypatch):
    rid = _proposal_for_editorial_revision(client, monkeypatch, approve=False)
    base = f"/runs/{rid}"
    url = base + "/implementation-checklist"
    assert client.get(url).status_code == 409
    assert client.post(base + "/approval", json={"decision": "approve", "by": "Test owner"}).status_code == 200
    checklist = client.get(url).json()
    assert checklist["proposal_version"] == "1"
    assert checklist["tasks"][0]["source"].endswith("Scope item 1")
    source = api.RUNS / "approvals" / rid / "approved.md"
    source.write_text("tampered", encoding="utf-8")
    assert client.get(url).status_code == 409


def test_confirmed_scope_addition_is_bound_to_the_approved_baseline_and_creates_one_draft(client, monkeypatch):
    rid = _proposal_for_editorial_revision(client, monkeypatch)
    source = api._load(rid)
    source["result"].update(
        meeting_intelligence={"requirements": []},
        agent_input_fingerprints={"meeting_intelligence": "saved-meeting-fingerprint"},
        estimation={"totals": {"new_build_hours": 40, "reuse_hours": 0}},
    )
    api._save(source)
    approved = api.RUNS / "approvals" / rid / "approved.md"
    before = approved.read_bytes()
    original = api._state_file(rid).read_bytes()
    change = {"requirement": "Export a monthly CSV for authorized accounting staff."}
    url = f"/runs/{rid}/scope-revision"
    preview = client.post(url + "-preview", json=change)
    assert preview.status_code == 200, preview.text
    assert len(list((api.RUNS / "api").glob("*.json"))) == 1
    payload = {**change, "preview_id": preview.json()["preview_id"]}
    assert client.post(url, json={**payload, "requirement": "Different new requirement"}).status_code == 409
    calls = []

    def revised(transcript, run_id, **options):
        calls.append(run_id)
        assert transcript == "Synthetic notes"
        assert options["baseline_meeting"]["fingerprint"] == "saved-meeting-fingerprint"
        assert options["revision_context"]["owner_confirmed_addition"] == preview.json()["requirement"]
        result = approval_result(run_id=run_id)
        result["estimation"] = {"totals": {"new_build_hours": 50, "reuse_hours": 2}}
        return result

    monkeypatch.setattr(api, "run_chain", revised)
    response = client.post(url, json=payload)
    assert response.status_code == 202, response.text
    child = response.json()["run_id"]
    assert client.post(url, json=payload).json()["run_id"] == child
    another = {"requirement": "Support scheduled PDF export."}
    token = client.post(url + "-preview", json=another).json()["preview_id"]
    assert client.post(url, json={**another, "preview_id": token}).status_code == 409
    assert calls == [child]
    assert client.get(f"/runs/{child}/proposal").json()["status"] == "awaiting_approval"
    assert client.get(f"/runs/{child}/implementation-checklist").status_code == 409
    comparison = client.get(f"/runs/{child}").json()["result"]["scope_revision"]
    assert comparison["before"]["hours"] == 40
    assert comparison["after"]["hours"] == 52
    assert approved.read_bytes() == before
    assert api._state_file(rid).read_bytes() == original


def test_scope_revision_refuses_to_run_without_saved_meeting(client, monkeypatch):
    rid = _proposal_for_editorial_revision(client, monkeypatch)
    result = client.post(f"/runs/{rid}/scope-revision-preview", json={"requirement": "Add CSV export"})
    assert result.status_code == 409
    assert "No agents were started" in result.json()["detail"]
    assert len(list((api.RUNS / "api").glob("*.json"))) == 1


def test_scope_recovery_rebuilds_only_the_proposal_and_keeps_the_old_approval(client, monkeypatch):
    from datetime import datetime, timezone
    from test_proposal import PRICING, SCOPE, build_dto, check_draft, draft

    rid = _proposal_for_editorial_revision(client, monkeypatch)
    source = api._load(rid)
    source["result"].update(meeting_intelligence={"requirements": []},
                            agent_input_fingerprints={"meeting_intelligence": "saved"})
    api._save(source)
    original = (api.RUNS / "approvals" / rid / "approved.md").read_bytes()
    url = f"/runs/{rid}/scope-revision"
    payload = {"requirement": "Export a monthly CSV."}
    preview = client.post(url + "-preview", json=payload).json()
    requirement = preview["requirement"]

    def blocked(transcript, run_id, **options):
        scope = {**SCOPE, "functional_requirements": [*SCOPE["functional_requirements"], requirement]}
        dto = build_dto(scope, None, PRICING, project_name="Synthetic portal",
                        customer_name="Example buyer", today=datetime.now(timezone.utc).date(),
                        version=options["proposal_version"])
        unsafe = draft(summary="Our internal costs are confidential.")
        _, problems = check_draft(unsafe, dto, PRICING)
        assert any(p.startswith("forbidden wording:") for p in problems)
        return {
            "run_id": run_id, "status": "blocked", "scope_requirements": scope,
            "risk_quality": {"status": "pass", "findings": []}, "financial": {"pricing": PRICING, "assessment": {}},
            "estimation": {"tasks": [{"requirement_ids": [requirement["id"]]}]},
            "confirmed_scope_deliverable": requirement,
            "proposal": {"status": "blocked", "problems": problems, "draft": unsafe},
            "blocking_reasons": [f"Proposal: {problem}" for problem in problems],
        }

    monkeypatch.setattr(api, "run_chain", blocked)
    child = client.post(url, json={**payload, "preview_id": preview["preview_id"]}).json()["run_id"]
    blocked_path = api._state_file(child)
    saved = blocked_path.read_bytes()
    monkeypatch.setattr(api, "run_chain", lambda *a, **k: pytest.fail("Recovery must not call agents"))
    assert client.get(f"/runs/{child}").json()["can_rebuild_scope_proposal"]
    response = client.post(f"/runs/{child}/revalidate-proposal")
    assert response.status_code == 200, response.text
    new = response.json()["run_id"]
    assert client.post(f"/runs/{child}/revalidate-proposal").json()["run_id"] == new
    proposal = client.get(f"/runs/{new}/proposal").json()
    assert proposal["status"] == "awaiting_approval" and proposal["version"] == "2"
    assert "Export a monthly CSV." in proposal["document"] and "internal costs" not in proposal["document"]
    assert "4048.50" in proposal["document"] and blocked_path.read_bytes() == saved
    assert (api.RUNS / "approvals" / rid / "approved.md").read_bytes() == original
    assert client.get(f"/runs/{rid}/proposal").json()["approved"]


def test_scope_recovery_does_not_allow_amount_or_pricing_failures():
    requirement = {"id": "FR-2", "text": "Add CSV export"}
    result = {
        "status": "blocked", "confirmed_scope_deliverable": requirement, "risk_quality": {},
        "estimation": {"tasks": [{"requirement_ids": ["FR-2"]}]}, "financial": {"pricing": {}, "assessment": {}},
        "proposal": {"status": "blocked", "draft": {}, "problems": ["internal amount (total_cost)"]},
        "blocking_reasons": ["Proposal: internal amount (total_cost)"],
    }
    state = {"status": "blocked", "input": {"scope_change": {"base_run_id": "base", "requirement": requirement}},
             "result": result}
    assert not api._has_recheckable_proposal(state)


def test_revision_context_uses_selected_parent_not_a_newer_sibling(monkeypatch):
    def state(run_id, parent_id, requirement):
        return {
            "id": run_id,
            "parent_run_id": parent_id,
            "input": {"transcript": "Synthetic notes"},
            "result": {
                "meeting_intelligence": {"decisions": [{"id": "D1", "text": requirement}]},
                "scope_requirements": {"functional_requirements": [{"id": "FR1", "text": requirement}]},
            },
        }

    original = state("original", None, "Preserve manual exports.")
    selected = state("selected", "original", "Support browser access.")
    sibling = state("sibling", "original", "Newer unrelated draft.")
    monkeypatch.setattr(api, "_lineage_states", lambda _lineage: [original, selected, sibling])
    context = api._revision_context("lineage", "selected", [], [])
    assert context["previous_scope_interpretation"] == selected["result"]["scope_requirements"]
    assert [item["text"] for item in context["previous_decisions"]] == [
        "Preserve manual exports.", "Support browser access.",
    ]

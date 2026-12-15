import pytest

from scopepilot import orchestrator
from scopepilot.guards import apply_adr_066, move_deferred_requirements, normalise_counts, normalise_plan


def blocked(*reasons, question=None, priority="must"):
    return {
        "status": "blocked",
        "blocking_reasons": list(reasons),
        "functional_requirements": [{"id": "FR-1", "priority": priority}],
        "open_questions": [{"id": "OQ-1", "text": question, "blocking": True}] if question else [],
    }


def test_non_blocking_reasons_are_downgraded():
    scope = blocked(
        "Missing critical information about volumes and scale of users and bookings.",
        "Missing deadline or desired end date for the project.",
        "Missing budget information.",
        question="Which integrations with external systems are needed?",
    )
    corrected, overridden = apply_adr_066(scope)

    assert (corrected["status"], corrected["blocking_reasons"]) == ("ready", [])
    assert corrected["open_questions"][0]["blocking"] is False
    assert len(overridden) == 4
    assert scope["status"] == "blocked"  # the input is not changed


@pytest.mark.parametrize(
    "scope",
    [
        blocked(),
        blocked("No must-have requirements were found."),
        blocked("It is unclear what users can do with their bookings."),
        blocked("Missing budget information.", "The login method is not decided."),
        blocked("Missing budget information.", question="What should the admin page show?"),
        blocked("The functionality of the payment integration is not described."),
        blocked("Missing budget information.", priority="should"),
    ],
)
def test_real_or_unexplained_blockers_stay(scope):
    assert apply_adr_066(scope) == (scope, [])


def test_requirements_about_a_later_phase_move_to_out_of_scope():
    def requirement(number, text):
        return {"id": f"FR-{number}", "text": text, "priority": "should", "source_item_ids": [f"REQ-{number}"], "source_quotes": ["q"]}

    scope = {
        "functional_requirements": [
            requirement(1, "Complete the MVP backend to finish the MVP."),
            requirement(2, "Test and verify that the MVP backend works well after completion."),
            requirement(3, "Evaluate version 2 after completing the MVP."),
            requirement(4, "Add the insurance checks in phase two."),
        ],
        "out_of_scope": [{"id": "OOS-1", "text": "Mobile app", "source_item_ids": [], "source_quotes": []}],
    }
    corrected, notes = move_deferred_requirements(scope)

    assert [item["id"] for item in corrected["functional_requirements"]] == ["FR-1", "FR-2"]
    assert [item["id"] for item in corrected["out_of_scope"]] == ["OOS-1", "OOS-2", "OOS-3"]
    assert corrected["out_of_scope"][1]["text"] == "Deferred to a later phase: Evaluate version 2 after completing the MVP."
    assert corrected["out_of_scope"][1]["source_item_ids"] == ["REQ-3"]
    assert len(notes) == 2 and len(scope["functional_requirements"]) == 4  # the input is not changed
    assert move_deferred_requirements(corrected) == (corrected, [])


def test_chain_continues_after_an_override(monkeypatch, four_steps):
    replies = iter([{}, blocked("Missing budget information."), {"requirement_mapping": []}, {"tasks": [{"id": "T-1", "type": "new_build", "role": "mid", "hours": 1, "low_hours": 1, "high_hours": 1}]}])
    monkeypatch.setattr(orchestrator, "call_agent", lambda name, content: next(replies))

    result = orchestrator.run_chain("transcript")

    assert result["status"] == "ready"
    assert result["guard_overrides"] == ["Missing budget information."]
    assert "solution_architecture" in result



def test_entities_and_capability_kinds_are_counted_once():
    def capability(name, size, fr, kind="notification"):
        return {"name": name, "kind": kind, "size": size, "requirement_ids": [fr]}

    counts, notes = normalise_counts(
        {
            "backend_core": {"entity_count": 3, "entities": ["Member", "member ", "Class"]},
            "backend_capabilities": [
                capability("Mail", "small", "FR-1"),
                capability("Payment", "small", "FR-3", "integration"),
                capability("Sync", "large", "FR-2"),
                capability("Calendar", "small", "FR-4", "integration"),
            ],
        }
    )

    assert counts["backend_core"]["entity_count"] == 2
    kept = {item["name"]: item["requirement_ids"] for item in counts["backend_capabilities"]}
    assert kept == {"Sync": ["FR-1", "FR-2"], "Payment": ["FR-3"], "Calendar": ["FR-4"]}
    assert len(notes) == 2


def test_weekends_are_moved_and_hours_recomputed():
    work = {"task_id": "T-1", "person_id": "md-01", "hours": 8, "start_date": "2027-01-30", "end_date": "2027-02-07"}
    plan, notes = normalise_plan({"assignments": [work, {**work, "task_id": "T-2"}], "hours_per_person": []})

    assert (plan["assignments"][0]["start_date"], plan["assignments"][0]["end_date"]) == ("2027-02-01", "2027-02-05")
    assert [(r["person_id"], r["hours"]) for r in plan["hours_per_person"]] == [("md-01", 16)]
    assert len(notes) == 3


def test_scope_revision_reuses_the_meeting_and_blocks_unapplied_requirements(monkeypatch):
    from scopepilot import orchestrator

    calls = []
    existing = {"id": "FR-1", "text": "List invoices"}
    addition = {"id": "FR-2", "text": "Export a monthly CSV"}
    meeting = {"requirements": [existing]}

    def mock(agent, agent_input):
        calls.append(agent)
        assert agent_input["meeting_intelligence"] == meeting
        assert agent_input["revision_context"]["owner_confirmed_addition"] == addition
        return {"status": "ready", "functional_requirements": [existing]}

    monkeypatch.setattr(orchestrator, "call_agent", mock)
    run = orchestrator.run_chain(
        "Synthetic unchanged transcript",
        baseline_meeting={"output": meeting, "fingerprint": "saved"},
        revision_context={"owner_confirmed_addition": addition, "confirmed_requirements": [existing]},
    )
    assert len(calls) == 1
    assert run["status"] == "blocked"
    assert "exact confirmed addition" in run["blocking_reasons"][0]
    assert "estimation" not in run and "proposal" not in run
    assert len(run["reused_agents"]) == 1


def test_volume_answer_preserves_unrelated_scope_and_updates_only_linked_assumptions(monkeypatch, four_steps):
    requirements = [
        {"id": "FR-1", "text": "Register bookings.", "priority": "must", "source_item_ids": ["REQ-1"]},
        {"id": "FR-2", "text": "Cancel bookings.", "priority": "must", "source_item_ids": ["REQ-2"]},
    ]
    assumptions = [
        {"id": "A-1", "text": "Assume 100 users.", "requires_approval": True, "source_item_ids": ["SOQ-1"]},
        {"id": "A-2", "text": "Staff use a web browser.", "requires_approval": True, "source_item_ids": ["REQ-1"]},
        {"id": "A-3", "text": "English interface.", "requires_approval": True, "source_item_ids": ["REQ-2"]},
    ]
    scope = {
        "status": "ready", "functional_requirements": requirements,
        "non_functional_requirements": [], "assumptions": assumptions,
    }
    revised = {
        "status": "ready", "functional_requirements": [requirements[0]],
        "non_functional_requirements": [],
        "assumptions": [
            {**assumptions[0], "text": "Plan for 500 users."},
            {**assumptions[1], "text": "Staff use a mobile app."},
        ],
    }
    context = {
        "previous_scope_interpretation": scope,
        "submitted_customer_answers": [{"clarification_id": "cl-1", "answer": "500 users", "complete": True}],
        "previous_customer_questions_and_answers": [
            {"id": "cl-1", "question": "What is the expected number of users?",
             "sources": [{"agent_id": "SOQ-1"}]}
        ],
        "clarification_only_revision": True,
    }

    def agent(name, content):
        if name == "scope-requirements-agent":
            return revised
        if name == "estimation-agent":
            return {"tasks": []}
        return {}

    monkeypatch.setattr(orchestrator, "call_agent", agent)
    result = orchestrator.run_chain("Synthetic meeting", revision_context=context)
    actual = result["scope_requirements"]
    assert actual["functional_requirements"] == requirements
    assert actual["assumptions"] == [{**assumptions[0], "text": "Plan for 500 users."}, *assumptions[1:]]
    assert scope["assumptions"] == assumptions


@pytest.mark.parametrize("complete", [True, False])
def test_only_a_complete_answer_can_remove_a_linked_assumption(complete):
    assumption = {"id": "A-1", "text": "Assume 100 users.", "source_item_ids": ["SOQ-1"]}
    context = {
        "previous_scope_interpretation": {"assumptions": [assumption]},
        "submitted_customer_answers": [{"clarification_id": "cl-1", "complete": complete}],
        "previous_customer_questions_and_answers": [{"id": "cl-1", "sources": [{"agent_id": "SOQ-1"}]}],
    }
    scope, _ = orchestrator._reconcile_clarification_scope({"assumptions": []}, context)
    assert scope["assumptions"] == ([] if complete else [assumption])


@pytest.mark.parametrize("linked", [False, True])
def test_exclusion_changes_require_a_link_to_the_answer(linked):
    exclusion = {"id": "OOS-1", "text": "No native app.", "source_item_ids": ["EXC-1"]}
    changed = {**exclusion, "text": "Native app in a later phase.",
               "source_item_ids": ["EXC-1", "SOQ-1"] if linked else ["EXC-1"]}
    context = {
        "previous_scope_interpretation": {"out_of_scope": [exclusion]},
        "submitted_customer_answers": [{"clarification_id": "cl-1", "complete": True}],
        "previous_customer_questions_and_answers": [{"id": "cl-1", "sources": [{"agent_id": "SOQ-1"}]}],
    }
    scope, _ = orchestrator._reconcile_clarification_scope({"out_of_scope": [changed]}, context)
    assert scope["out_of_scope"] == [changed if linked else exclusion]


@pytest.mark.parametrize(
    ("source_ids", "expected_status"),
    [([], "blocked"), (["SOQ-2"], "blocked"), (["SOQ-1"], "ready"), (["cl-1"], "ready")],
)
def test_new_exclusion_requires_a_link_to_the_submitted_answer(monkeypatch, four_steps, source_ids, expected_status):
    existing = {"id": "OOS-1", "text": "No native app.", "source_item_ids": ["EXC-1"]}
    addition = {"id": "OOS-2", "text": "No bulk imports.", "source_item_ids": source_ids}
    context = {
        "clarification_only_revision": True,
        "previous_scope_interpretation": {"out_of_scope": [existing]},
        "submitted_customer_answers": [{"clarification_id": "cl-1", "answer": "No bulk imports.", "complete": True}],
        "previous_customer_questions_and_answers": [{"id": "cl-1", "sources": [{"agent_id": "SOQ-1"}]}],
    }
    calls = []

    def agent(name, content):
        calls.append(name)
        if name == "scope-requirements-agent":
            return {"status": "ready", "out_of_scope": [addition]}
        if name == "estimation-agent":
            return {"tasks": []}
        return {}

    monkeypatch.setattr(orchestrator, "call_agent", agent)
    result = orchestrator.run_chain("Synthetic meeting", revision_context=context)
    assert result["status"] == expected_status
    assert result["scope_requirements"]["out_of_scope"] == (
        [existing, addition] if expected_status == "ready" else [existing]
    )
    if expected_status == "blocked":
        assert "without a traceable answer" in result["blocking_reasons"][0]
        assert "estimation-agent" not in calls


def test_conflicting_new_exclusion_blocks_instead_of_silently_restoring_scope():
    requirement = {"id": "FR-1", "text": "Register bookings.", "source_item_ids": ["REQ-1"]}
    context = {
        "previous_scope_interpretation": {"functional_requirements": [requirement]},
        "submitted_customer_answers": [{"clarification_id": "cl-1", "complete": True}],
    }
    scope, _ = orchestrator._reconcile_clarification_scope(
        {"status": "ready", "functional_requirements": [],
         "out_of_scope": [{"id": "OOS-1", "text": "No bookings.", "source_item_ids": ["REQ-1", "cl-1"]}]},
        context,
    )
    assert scope["status"] == "blocked"
    assert "conflicts" in scope["blocking_reasons"][0]


def test_unattributed_new_scope_blocks_instead_of_disappearing():
    context = {
        "previous_scope_interpretation": {"functional_requirements": []},
        "submitted_customer_answers": [{"clarification_id": "cl-1", "complete": True}],
    }
    scope, _ = orchestrator._reconcile_clarification_scope(
        {"status": "ready", "functional_requirements": [
            {"id": "FR-1", "text": "Add payments.", "source_item_ids": ["REQ-1"]},
        ]},
        context,
    )
    assert scope["status"] == "blocked"
    assert "without a traceable answer" in scope["blocking_reasons"][0]


@pytest.mark.parametrize(
    ("requirement", "overview", "status"),
    [
        ("Size for 10 concurrent active users and 30 customer meetings per month.",
         "Plan for 500 concurrent users and 250 monthly meetings.", "blocked"),
        ("Allow users to book a meeting.", "Plan for 500 concurrent users and 250 monthly meetings.", "blocked"),
        ("Size for 500 concurrent active users and 250 customer meetings per month.",
         "Plan for 10 concurrent users and 30 monthly meetings.", "blocked"),
        ("Size for 500 concurrent active users and 250 customer meetings per month.",
         "Plan for 500 concurrent users and 250 monthly meetings.", "ready"),
    ],
)
def test_confirmed_volume_must_reach_requirements_before_estimation(monkeypatch, four_steps, requirement, overview, status):
    old = {"id": "NFR-1", "text": "Dimension the service after the customer clarifies usage.", "source_item_ids": ["SOQ-1"]}
    unrelated = {"id": "FR-2", "text": "Allow cancellation.", "source_item_ids": ["REQ-2"]}
    exclusion = {"id": "OOS-1", "text": "No native app.", "source_item_ids": ["EX-1"]}
    context = {
        "clarification_only_revision": True,
        "previous_scope_interpretation": {
            "non_functional_requirements": [old], "functional_requirements": [unrelated],
            "out_of_scope": [exclusion],
        },
        "submitted_customer_answers": [{
            "clarification_id": "cl-1", "complete": True,
            "answer": "Opptil 500 samtidige aktive brukere og 250 kundemøter per måned.",
        }],
        "previous_customer_questions_and_answers": [
            {"id": "cl-1", "category": "volume", "sources": [{"agent_id": "SOQ-1"}]},
        ],
    }
    calls = []

    def agent(name, content):
        calls.append(name)
        if name == "scope-requirements-agent":
            assert content["revision_context"]["confirmed_volume_answers"] == [
                {"clarification_id": "cl-1", "concurrent_users": 500, "monthly_meetings": 250}
            ]
            return {"status": "ready", "project_overview": overview,
                    "non_functional_requirements": [{**old, "text": requirement}]}
        return {"tasks": []} if name == "estimation-agent" else {}

    monkeypatch.setattr(orchestrator, "call_agent", agent)
    result = orchestrator.run_chain("Synthetic meeting", revision_context=context)
    assert result["status"] == status
    assert result["scope_requirements"]["functional_requirements"] == [unrelated]
    assert result["scope_requirements"]["out_of_scope"] == [exclusion]
    assert ("estimation-agent" in calls) == (status == "ready")
    if status == "blocked":
        assert result["unapplied_clarification_ids"] == ["cl-1"]
        assert any("Confirmed volume and project scope disagree" in reason for reason in result["blocking_reasons"])


def test_ambiguous_or_partial_volume_is_not_promoted_to_a_confirmed_count():
    from scopepilot.volume_answers import confirmed_volumes

    context = {
        "previous_customer_questions_and_answers": [{"id": "q", "category": "volume"}],
        "submitted_customer_answers": [{"clarification_id": "q", "complete": True,
                                        "answer": "100–500 concurrent users and 1200 registered users."}],
    }
    assert confirmed_volumes(context) == []
    context["submitted_customer_answers"][0].update(answer="500 concurrent users", complete=False)
    assert confirmed_volumes(context) == []


def test_confirmed_volume_survives_a_retry_but_is_not_reused_after_reopening():
    from scopepilot.volume_answers import confirmed_volumes

    record = {"id": "q", "category": "volume", "status": "answered",
              "answers": [{"text": "500 concurrent users", "complete": True}]}
    context = {"previous_customer_questions_and_answers": [record]}
    assert confirmed_volumes(context) == [{"clarification_id": "q", "concurrent_users": 500}]
    record["status"] = "reopened"
    assert confirmed_volumes(context) == []

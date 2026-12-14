import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from scopepilot import clarifications as c


AT = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)


def question(text="What is the deployment region?", *, origin="scope", blocking=True, **extra):
    value = {"origin": origin, "id": "OQ-1", "text": text, **extra}
    if origin == "scope":
        value["blocking"] = blocking
        value.setdefault("source_item_ids", ["REQ-1"])
    else:
        value.setdefault("source_quote", "Synthetic quote")
    return value


def revision(previous=(), questions=(), answers=(), *, number=1, **options):
    return c.reconcile_revision("lineage-a", f"run-{number}", number, list(previous),
                                list(answers), list(questions), at=AT, **options)


def test_stable_ids_use_lineage_category_and_normalized_text_not_agent_id():
    first, _ = revision(questions=[question()])
    second, report = revision(first, [question("WHAT IS THE DEPLOYMENT REGION!!!", id="OQ-99")], number=2)
    assert len(second) == 1
    assert first[0]["id"] == second[0]["id"]
    assert report["counts"] == {"new": 0, "repeated": 1, "resolved": 0}
    assert report["decisions"][0]["match"] == "exact"
    assert c.clarification_id("lineage-a", "scope", "Hello?") == c.clarification_id("lineage-a", "scope", "hello!")
    assert c.clarification_id("lineage-b", "scope", "Hello?") != c.clarification_id("lineage-a", "scope", "Hello?")
    assert c.clarification_id("lineage-a", "budget", "Hello?") != c.clarification_id("lineage-a", "scope", "Hello?")


def test_fuzzy_lead_in_matches_but_uncertain_similarities_are_not_suppressed():
    initial, _ = revision(questions=[question()])
    second, report = revision(initial, [question("Please clarify the deployment region.")], number=2)
    assert len(second) == 1
    assert report["decisions"][0]["match"] == "fuzzy"
    third, report = revision(second, [question("What is not the deployment region?")], number=3)
    assert len(third) == 2
    assert report["counts"]["new"] == 1
    assert report["decisions"][0]["possible_duplicate_ids"] == [initial[0]["id"]]
    assert len(second[0]["aliases"]) == 2


def test_ambiguous_fuzzy_match_does_not_choose_a_candidate():
    # Distinct unprefixed issues can both become plausible matches.
    records, _ = revision(questions=[
        question("What is the deployment region?"),
        question("The deployment region"),
    ])
    # Introduce a second, valid stored alias with the same conservative core.
    records[1]["aliases"].append("please specify the deployment region")
    result, report = revision(records, [question("Please clarify the deployment region")], number=2)
    assert len(result) == 3
    assert sorted(report["decisions"][0]["possible_duplicate_ids"]) == sorted(r["id"] for r in records)


def test_scope_source_classifies_and_meeting_does_not_invent_blocking():
    records, report = revision(questions=[
        question("Please clarify the release budget", origin="meeting", category="budget"),
        question("Please clarify the delivery schedule", blocking=False, category="schedule"),
        question("Please clarify the account feature", blocking=True),
    ])
    assert [(r["blocking"], r["materiality"], r["priority"]) for r in records] == [
        (None, "unknown", "important"), (False, "non_critical", "optional"), (True, "material", "blocking")
    ]
    assert report["progress"]["unresolved_material"] == 1
    updated, _ = revision(records, [question("What is the release budget", blocking=False, category="budget")], number=2)
    assert len(updated) == 3
    assert updated[0]["blocking"] is False
    # Conflicting scope sources never silently downgrade an established blocker.
    updated, _ = revision(updated, [question("Please clarify the account feature", blocking=False)], number=3)
    assert updated[2]["blocking"] is True


def test_resolved_history_requires_reason_to_reopen_and_omissions_do_not_resolve():
    first, _ = revision(questions=[question()])
    issue = first[0]["id"]
    omitted, report = revision(first, number=2)
    assert omitted[0]["status"] == "open"
    assert report["counts"]["resolved"] == 0
    resolved, report = revision(omitted, [question()], number=3, resolutions={issue: "Explicitly confirmed"})
    assert report["counts"] == {"new": 0, "repeated": 1, "resolved": 1}
    assert resolved[0]["status"] == "resolved"
    assert resolved[0]["events"][-2]["reason"] == "Explicitly confirmed"
    assert c.progress(first, resolved)["resolved_ids"] == [issue]
    with pytest.raises(ValueError, match="reason"):
        c.transition(resolved, issue, "reopened", reason=" ", at=AT)
    with pytest.raises(ValueError, match="new evidence"):
        c.transition(resolved, issue, "reopened", reason="New evidence", at=AT)
    reopened = c.transition(resolved, issue, "reopened", reason="New evidence", evidence="A new synthetic quote", at=AT)
    assert reopened[0]["events"][:len(resolved[0]["events"])] == resolved[0]["events"]
    assert reopened[0]["events"][-1]["reason"] == "New evidence"


def test_partial_complete_and_changed_answers_preserve_history_and_do_not_invent_content():
    first, _ = revision(questions=[question()])
    issue = first[0]["id"]
    partial, report = revision(first, answers=[{"clarification_id": issue, "answer": "Possibly north"}], number=2)
    assert partial[0]["status"] == "open"
    assert partial[0]["answers"][0]["complete"] is False
    assert report["progress"]["stalled"] is True
    partial, _ = revision(partial, [question()], number=3)
    assert partial[0]["status"] == "open"
    complete, report = revision(partial, answers=[{"clarification_id": issue, "answer": "North",
                                                    "complete": True}], number=4)
    assert complete[0]["status"] == "reopened"
    assert [a["text"] for a in complete[0]["answers"]] == ["Possibly north", "North"]
    assert complete[0]["answers"][1]["changed"] is True
    assert report["progress"]["meaningful_progress"] is False
    confirmed, confirmation_report = revision(complete, answers=[{"clarification_id": issue, "answer": "North",
                                                                  "complete": True}], number=5)
    assert confirmed[0]["status"] == "answered"
    assert confirmation_report["progress"]["newly_answered_ids"] == [issue]
    changed, report = revision(confirmed, answers=[{"clarification_id": issue, "answer": "South",
                                                     "complete": True}], number=6)
    assert changed[0]["answers"][:3] == confirmed[0]["answers"]
    assert changed[0]["answers"][-1]["changed"] is True
    assert changed[0]["status"] == "reopened"
    assert changed[0]["customer_answer"] == "South"
    assert "changed answer" in changed[0]["reopening_justification"]
    assert report["progress"]["meaningful_progress"] is False
    assert report["progress"]["stalled"] is True


def test_stall_requires_existing_unresolved_material_and_new_questions_are_not_progress():
    first, report = revision(questions=[question()])
    assert report["progress"]["stalled"] is False
    second, report = revision(first, [question("Which export format is required?", blocking=True)], number=2)
    assert report["counts"]["new"] == 1
    assert report["progress"]["unresolved_material"] == 2
    assert report["progress"]["stalled"] is True
    third, report = revision(second, number=3, resolutions={first[0]["id"]: "No longer relevant"})
    assert report["progress"]["stalled"] is False
    assert report["progress"]["meaningful_progress"] is True
    _, report = revision(third, number=4, resolutions={second[1]["id"]: "Agreed"})
    assert report["progress"]["unresolved_material"] == 0
    assert report["progress"]["stalled"] is False
    noncritical, _ = revision(questions=[question(blocking=False)])
    _, report = revision(noncritical, number=2)
    assert report["progress"]["stalled"] is False


def test_safe_reports_pure_inputs_json_and_utc_history():
    original, _ = revision(questions=[question()])
    snapshot = deepcopy(original)
    issue = original[0]["id"]
    records, report = c.reconcile_revision(
        "lineage-a", "run-2", 2, original,
        [{"clarification_id": issue, "answer": "Synthetic secret answer", "complete": True}],
        [question("Please clarify the deployment region", origin="meeting")],
        at=AT.astimezone(timezone(timedelta(hours=2))),
    )
    assert original == snapshot
    assert records[0]["answers"][0]["at"] == "2026-12-14T10:00:00Z"
    assert records[0]["answers"][0]["run_id"] == "run-2"
    assert records[0]["sources"][-1]["revision"] == 2
    serialized = json.dumps(report)
    for private in ("Synthetic secret answer", "Synthetic quote", "deployment region", "OQ-1"):
        assert private not in serialized
    json.dumps(records)


def test_transitions_and_append_only_validation():
    records, _ = revision(questions=[question()])
    issue = records[0]["id"]
    deferred = c.transition(records, issue, "deferred", reason="Awaiting decision", at=AT)
    customer_answer = c.add_answer(deferred, issue, "yes", complete=True, at=AT)
    assert customer_answer[0]["status"] == "reopened"
    reopened = c.transition(deferred, issue, "reopened", reason="Decision available", at=AT)
    assert reopened[0]["status"] == "reopened"
    altered = deepcopy(reopened)
    altered[0]["events"].pop(0)
    with pytest.raises(ValueError, match="append-only"):
        c.progress(deferred, altered)
    with pytest.raises(ValueError, match="preserve"):
        c.progress(records, [])


def test_reemitted_deferred_question_reopens_with_agent_provenance():
    first, _ = revision(questions=[question()])
    issue = first[0]["id"]
    deferred = c.transition(first, issue, "deferred", reason="Awaiting customer decision", at=AT)
    reopened, report = revision(deferred, [question(origin="meeting", id="OQ-44")], number=2)

    assert reopened[0]["status"] == "reopened"
    assert "Deferred question re-emitted" in reopened[0]["reopening_justification"]
    assert reopened[0]["events"][-2]["agent"] == "Meeting Intelligence"
    assert reopened[0]["events"][-2]["run_id"] == "run-2"
    assert report["counts"]["repeated"] == 1


@pytest.mark.parametrize("changes, error", [
    ({"revision": True}, TypeError),
    ({"revision": -1}, ValueError),
    ({"at": datetime(2026, 1, 1)}, ValueError),
    ({"lineage_id": ""}, ValueError),
    ({"submitted_answers": "not a list"}, TypeError),
    ({"questions": [{"id": "x", "text": "Question", "origin": "bad"}]}, ValueError),
    ({"questions": [question(blocking="false")]}, TypeError),
    ({"questions": [question(source_item_ids="REQ")]}, TypeError),
    ({"questions": [question(category="invented")]}, ValueError),
    ({"questions": [question(text="???")]}, ValueError),
])
def test_bad_inputs_are_rejected(changes, error):
    arguments = dict(lineage_id="lineage-a", run_id="run-a", revision=1, prior_records=[],
                     submitted_answers=[], questions=[], at=AT)
    arguments.update(changes)
    with pytest.raises(error):
        c.reconcile_revision(**arguments)


def test_wrong_lineage_invalid_answer_and_missing_resolution_are_rejected():
    records, _ = revision(questions=[question()])
    with pytest.raises(ValueError, match="another lineage"):
        c.reconcile_revision("other", "run", 2, records, [], [], at=AT)
    with pytest.raises(TypeError, match="complete"):
        revision(records, answers=[{"clarification_id": records[0]["id"], "answer": "x", "complete": 1}], number=2)
    with pytest.raises(ValueError, match="unknown resolution"):
        revision(records, number=2, resolutions={"not-an-id": "reason"})


def test_zero_revision_missing_blocking_and_bad_persisted_history():
    raw = question()
    del raw["blocking"]
    records, report = revision(questions=[raw], number=0)
    assert records[0]["blocking"] is None
    assert report["progress"]["stalled"] is False
    invalid = deepcopy(records)
    invalid[0]["aliases"] = [12]
    with pytest.raises(TypeError, match="question"):
        revision(invalid, number=1)


def test_internal_operators_and_numbers_are_never_normalized_away():
    records, report = revision(questions=[
        question("Is X = Y?"),
        question("Is X != Y?"),
        question("Is the threshold 1.5?"),
        question("Is the threshold 15?"),
    ])
    assert len(records) == 4
    assert report["counts"]["new"] == 4


@pytest.mark.parametrize("original, paraphrase, category", [
    ("What is the budget cap?", "What is the approved budget?", "budget"),
    ("What is the expected user volume?", "How many users are expected?", "volume"),
    ("What is the expected user scale?", "What is the user count?", "volume"),
    ("What is the deadline?", "What is the delivery date?", "schedule"),
    ("Which external systems are required?", "What integrations are needed?", "integration"),
])
def test_clear_checklist_paraphrases_match_topic(original, paraphrase, category):
    first, _ = revision(questions=[question(original, origin="meeting")])
    second, report = revision(first, [question(paraphrase, blocking=False)], number=2)
    assert len(second) == 1
    assert second[0]["category"] == category
    assert report["decisions"][0]["match"] == "topic"
    assert second[0]["blocking"] is False


@pytest.mark.parametrize("original, different", [
    ("What is the budget cap?", "What is not the budget cap?"),
    ("What is the budget cap for project Alpha?", "What is the budget cap for project Beta?"),
    ("What is the expected user volume?", "What is the peak user volume?"),
    ("What is the user count?", "What is the transaction volume?"),
    ("What is the expected scale?", "What is the user count?"),
    ("What is the delivery date?", "What is the design deadline?"),
    ("What integrations are required?", "What integrations are not required?"),
    ("Which external systems are required?", "Which external systems are required for billing?"),
])
def test_uncertain_negated_and_qualified_topics_remain_distinct(original, different):
    first, _ = revision(questions=[question(original)])
    second, report = revision(first, [question(different)], number=2)
    assert len(second) == 2
    assert report["counts"]["new"] == 1


@pytest.mark.parametrize("text, category", [
    ("What is the approved budget?", "budget"),
    ("How many users are expected?", "volume"),
    ("What is the delivery deadline?", "schedule"),
    ("Which external systems are needed?", "integration"),
    ("What deployment architecture is needed?", "technical"),
    ("Which privacy regulation applies?", "compliance"),
    ("What is the key risk?", "risk"),
    ("Which product feature is required?", "scope"),
    ("Who is the contact?", "other"),
])
def test_category_is_inferred_without_agent_category(text, category):
    records, _ = revision(questions=[question(text)])
    assert records[0]["category"] == category


def test_record_fields_sources_and_events_have_revision_provenance():
    records, _ = revision(questions=[question(origin="meeting", source_quote="Synthetic evidence")], number=0)
    record = records[0]
    assert record["created_at"] == "2026-12-14T10:00:00Z"
    assert record["originating_agent"] == "Meeting Intelligence"
    assert record["originating_run_id"] == "run-0"
    assert record["introduced_in_revision"] == 0
    assert record["new_reason"]
    assert record["evidence"] == ["Synthetic evidence"]
    assert record["customer_answer"] is None
    assert record["resolved_at"] is None and record["resolution_reason"] is None
    assert record["reopening_justification"] is None
    for entry in record["sources"] + record["events"]:
        assert entry["agent"] == "Meeting Intelligence"
        assert entry["run_id"] == "run-0" and entry["revision"] == 0
        assert entry["at"] == record["created_at"]
    answer, _ = revision(records, answers=[{"clarification_id": record["id"], "answer": "North",
                                             "complete": True}], number=1)
    assert answer[0]["customer_answer"] == "North"
    assert answer[0]["answer_history"] == [{"answer": "North", "created_at": record["created_at"],
                                             "run_id": "run-1", "changed": False}]
    assert answer[0]["events"][-1]["agent"] == "Customer"


def test_identical_reemission_does_not_reopen_a_complete_answer():
    first, _ = revision(questions=[question(origin="meeting", source_quote="Customer confirmed North.")])
    issue = first[0]["id"]
    answered, _ = revision(first, answers=[{"clarification_id": issue, "answer": "North", "complete": True}], number=2)
    repeated, report = revision(
        answered,
        [question(origin="meeting", id="OQ-44", source_quote="Customer confirmed North.")],
        number=3,
    )
    assert repeated[0]["status"] == "answered"
    assert repeated[0]["customer_answer"] == "North"
    assert not any(event["kind"] == "reopened" for event in repeated[0]["events"])
    assert repeated[0]["events"][-1]["kind"] == "repeated"
    assert (repeated[0]["sources"][-1]["agent"], repeated[0]["sources"][-1]["run_id"],
            repeated[0]["sources"][-1]["revision"]) == ("Meeting Intelligence", "run-3", 3)
    assert report["counts"]["repeated"] == 1


def test_identical_answered_questions_converge_across_revisions():
    records, _ = revision(questions=[question(origin="meeting", source_quote="Customer confirmed North.")])
    issue = records[0]["id"]
    records, _ = revision(
        records,
        answers=[{"clarification_id": issue, "answer": "North", "complete": True}],
        number=2,
    )
    records = c.transition(records, issue, "resolved", reason="Customer confirmed North.",
                           at=AT, run_id="run-2", revision=2, actor="System")

    for number in range(3, 7):
        records, report = revision(
            records,
            [question(origin="meeting", id=f"OQ-{number}", source_quote="Customer confirmed North.")],
            number=number,
        )
        assert records[0]["status"] == "resolved"
        assert records[0]["id"] == issue
        assert report["counts"]["repeated"] == 1
        assert records[0]["events"][-1]["kind"] == "repeated"


def test_resolved_reemission_needs_new_evidence_or_changed_assessment():
    original, _ = revision(questions=[question(origin="meeting", source_quote="Original evidence"),
                                       question(blocking=False)])
    issue = original[0]["id"]
    answered, _ = revision(original, answers=[
        {"clarification_id": issue, "answer": "North", "complete": True},
    ], number=2)
    resolved, _ = revision(answered, number=3, resolutions={issue: "Confirmed"})
    assert resolved[0]["resolved_at"] == "2026-12-14T10:00:00Z"
    assert resolved[0]["resolution_reason"] == "Confirmed"
    same, _ = revision(resolved, [question(origin="meeting", id="OQ-99", source_quote="  ORIGINAL evidence  "),
                                  question(id="OQ-100", blocking=False, source_item_ids=["NEW-TRANSIENT"])], number=4)
    assert same[0]["status"] == "resolved"
    assert same[0]["evidence"] == ["Original evidence"]
    with_evidence, _ = revision(
        same,
        [question(origin="meeting", source_quote="The deployment region is now South, not North.")],
        number=5,
    )
    assert with_evidence[0]["status"] == "reopened"
    assert with_evidence[0]["evidence"] == [
        "Original evidence",
        "The deployment region is now South, not North.",
    ]
    assert with_evidence[0]["resolution_reason"] == "Confirmed"
    assert "new source evidence" in with_evidence[0]["reopening_justification"]
    assert "owner review is required" in with_evidence[0]["reopening_justification"]
    assert with_evidence[0]["events"][-2]["reason"] == with_evidence[0]["reopening_justification"]
    assert with_evidence[0]["sources"][-1]["source_quote"] == "The deployment region is now South, not North."
    assert with_evidence[0]["answers"][0]["text"] == "North"
    with_changed_blocking, _ = revision(same, [question(blocking=True)], number=5)
    assert with_changed_blocking[0]["status"] == "reopened"
    assert with_changed_blocking[0]["priority"] == "blocking"
    assert "changed blocking assessment" in with_changed_blocking[0]["reopening_justification"]


def test_new_and_changed_answers_can_reopen_resolved_but_same_answer_cannot():
    first, _ = revision(questions=[question()])
    issue = first[0]["id"]
    answered, _ = revision(first, answers=[{"clarification_id": issue, "answer": "North", "complete": True}], number=2)
    resolved, _ = revision(answered, number=3, resolutions={issue: "Reviewed"})
    with pytest.raises(ValueError, match="reopen"):
        revision(resolved, answers=[{"clarification_id": issue, "answer": "North", "complete": True}], number=4)
    changed, _ = revision(resolved, answers=[{"clarification_id": issue, "answer": "South", "complete": False}], number=4)
    assert changed[0]["status"] == "reopened"
    assert changed[0]["answer_history"][0]["answer"] == "North"
    assert changed[0]["answer_history"][1]["changed"] is True
    assert changed[0]["resolution_reason"] == "Reviewed"


def test_old_helper_records_are_upgraded_without_changing_history():
    first, _ = revision(questions=[question()])
    record = first[0]
    for key in ("created_at", "resolved_at", "resolution_reason", "reopening_justification",
                "originating_agent", "originating_run_id", "customer_answer", "evidence",
                "new_reason", "introduced_in_revision", "answer_history"):
        record.pop(key)
    record["materiality"] = "non_material"
    record["priority"] = "normal"
    record["category"] = "scope"  # The old helper defaulted every unclassified issue to scope.
    record["id"] = c.clarification_id("lineage-a", "scope", record["question"])
    upgraded, report = revision(first, questions=[question()], number=2)
    assert len(upgraded) == 1
    assert report["counts"]["repeated"] == 1
    assert upgraded[0]["id"] == record["id"]
    assert upgraded[0]["events"][:len(record["events"])] == record["events"]
    assert upgraded[0]["category"] == "scope"
    assert upgraded[0]["materiality"] == "material"
    assert upgraded[0]["priority"] == "blocking"
    assert upgraded[0]["originating_run_id"] == "run-1"


def test_manual_reopen_requires_new_evidence_or_a_changed_assessment():
    first, _ = revision(questions=[question(blocking=False)])
    issue = first[0]["id"]
    resolved, _ = revision(first, number=2, resolutions={issue: "Explicitly confirmed"})
    with pytest.raises(ValueError, match="new evidence"):
        c.transition(resolved, issue, "reopened", reason="Same assessment", blocking=False, at=AT)
    reopened = c.transition(resolved, issue, "reopened", reason="Scope assessment changed", blocking=True,
                            run_id="run-3", revision=3, at=AT)
    assert reopened[0]["priority"] == "blocking"
    assert reopened[0]["events"][-1]["blocking_assessment"] is True
    assert reopened[0]["events"][-1]["revision"] == 3


def test_first_scope_blocking_assessment_reopens_a_resolved_unknown():
    first, _ = revision(questions=[question(origin="meeting")])
    issue = first[0]["id"]
    resolved, _ = revision(first, number=2, resolutions={issue: "Explicitly confirmed"})
    updated, _ = revision(resolved, [question(blocking=True)], number=3)
    assert updated[0]["status"] == "reopened"
    assert "changed blocking assessment" in updated[0]["reopening_justification"]


def test_duplicate_answers_in_one_revision_are_rejected():
    first, _ = revision(questions=[question()])
    answer = {"clarification_id": first[0]["id"], "answer": "North", "complete": True}
    with pytest.raises(ValueError, match="one answer"):
        revision(first, answers=[answer, answer], number=2)

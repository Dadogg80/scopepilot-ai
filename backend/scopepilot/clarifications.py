"""Pure, JSON-compatible clarification lifecycle for a single lineage.

The caller supplies an aware timestamp and persists the returned snapshots. No
question disappears merely because an agent omits it in a later revision.
Only explicit resolution or a complete owner-confirmed answer changes it to
resolved. Reopening requires a reason; resolved issues additionally require
new evidence or a changed assessment.
Fuzzy matching uses identical subjects or narrowly defined checklist phrases.
Similarity suggestions never suppress a question. IDs use the first wording,
so snapshots (including aliases) must be carried forward between revisions.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from difflib import SequenceMatcher
import hashlib
import json
import re
import unicodedata


CATEGORIES = frozenset({"scope", "technical", "schedule", "budget", "volume", "integration",
                        "compliance", "risk", "administrative", "other"})
STATUSES = frozenset({"open", "answered", "resolved", "deferred", "reopened"})
MATERIALITIES = frozenset({"material", "non_critical", "unknown"})
PRIORITIES = frozenset({"blocking", "important", "optional"})
_LEADS = ("please clarify ", "please specify ", "what is ")
_AGENTS = {"meeting": "Meeting Intelligence", "scope": "Scope & Requirements"}
_CATEGORY_PATTERNS = (
    ("compliance", r"\b(compliance|regulatory|regulation|gdpr|privacy)\b"),
    ("risk", r"\b(risks?|threats?)\b"),
    ("budget", r"\b(budget|funding|spending cap)\b"),
    ("volume", r"\b(volume|volumes|users?|scale|traffic|transactions?)\b"),
    ("schedule", r"\b(schedule|deadline|delivery date|timeline|milestone)\b"),
    ("integration", r"\b(integrations?|external systems?|third.party systems?)\b"),
    ("technical", r"\b(technical|technology|deployment|architecture|hosting|infrastructure)\b"),
    ("scope", r"\b(scope|requirements?|features?|functionality|deliverables?)\b"),
)
# Full matches intentionally reject qualifiers, negations, named systems and
# different measures (e.g. concurrent users versus total users).
_TOPICS = {
    "budget": (r"(?:what is|please clarify|please specify) (?:the )?(?:budget cap|approved budget|budget limit)",
               r"(?:what is|please clarify|please specify) (?:the )?(?:maximum|maximum approved) budget"),
    "volume": (r"(?:what is|please clarify|please specify) (?:the )?(?:expected )?(?:user volume|number of users|user count|user scale)",
               r"how many users (?:are expected|will use (?:the )?system)"),
    "schedule": (r"(?:what is|please clarify|please specify) (?:the )?(?:deadline|delivery date|delivery deadline)",),
    "integration": (r"(?:what|which) (?:external systems|integrations) (?:are required|are needed)",
                    r"(?:what|which) external systems (?:need|require) integration"),
}


def _infer_category(text: str) -> str:
    for category, pattern in _CATEGORY_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return category
    return "other"


def _topic(normalized: str, category: str) -> str | None:
    if any(re.fullmatch(pattern, normalized) for pattern in _TOPICS.get(category, ())):
        return category
    return None


def _evidence_key(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _new_evidence(record: dict, evidence: str | None) -> bool:
    return bool(evidence and _evidence_key(evidence) not in {_evidence_key(item) for item in record["evidence"]})


def _text(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be blank")
    return value.strip()


def _timestamp(value: datetime) -> str:
    if not isinstance(value, datetime):
        raise TypeError("at must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("at must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_question(text: str) -> str:
    """Normalize Unicode, casing, whitespace and terminal sentence punctuation.

    Internal punctuation is retained: e.g. ``=`` and ``!=`` must not collapse.
    """
    text = unicodedata.normalize("NFKC", _text(text, "question")).casefold()
    normalized = " ".join(text.split()).rstrip("?.!").rstrip()
    if not any(char.isalnum() or char == "_" for char in normalized):
        raise ValueError("question must contain a word or number")
    return normalized


def clarification_id(lineage_id: str, category: str, question: str) -> str:
    lineage_id = _text(lineage_id, "lineage_id")
    category = _category(category)
    identity = [lineage_id, category, normalize_question(question)]
    encoded = json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "cl-" + hashlib.sha256(encoded).hexdigest()


def _category(value: object) -> str:
    value = _text(value, "category")
    if value not in CATEGORIES:
        raise ValueError("unsupported category")
    return value


def _core(normalized: str) -> str | None:
    for lead in _LEADS:
        if normalized.startswith(lead):
            core = normalized[len(lead):]
            return core if len(core.split()) >= 3 else None
    return None


def _records(records: list[dict], lineage_id: str | None = None) -> list[dict]:
    if not isinstance(records, list):
        raise TypeError("records must be a list")
    result = deepcopy(records)
    seen = set()
    for record in result:
        if not isinstance(record, dict):
            raise TypeError("record must be a dict")
        record_id = _text(record["id"], "record id")
        if record_id in seen:
            raise ValueError("duplicate clarification id")
        seen.add(record_id)
        if lineage_id is not None and record["lineage_id"] != lineage_id:
            raise ValueError("record belongs to another lineage")
        _text(record["lineage_id"], "lineage_id")
        _category(record["category"])
        # Upgrade snapshots produced by the initial helper without changing
        # IDs, provenance, or historical entries.
        if "created_at" not in record and record["category"] == "scope":
            record["legacy_scope_category"] = True
        record["materiality"] = {"non_material": "non_critical"}.get(record["materiality"], record["materiality"])
        record["priority"] = {"high": "blocking", "normal": "optional", "unknown": "important"}.get(
            record["priority"], record["priority"])
        if record["status"] not in STATUSES or record["materiality"] not in MATERIALITIES or record["priority"] not in PRIORITIES:
            raise ValueError("invalid record state")
        if record["blocking"] is not None and type(record["blocking"]) is not bool:
            raise TypeError("blocking must be a bool or None")
        _text(record["question"], "record question")
        for key in ("aliases", "answers", "events", "sources"):
            if not isinstance(record[key], list):
                raise TypeError(f"{key} must be a list")
        if not record["aliases"]:
            raise ValueError("record must have an alias")
        for alias in record["aliases"]:
            if normalize_question(alias) != alias:
                raise ValueError("alias must be normalized")
        for answer in record["answers"]:
            if not isinstance(answer, dict):
                raise TypeError("answer history entry must be a dict")
            _text(answer["text"], "answer")
            _text(answer["at"], "answer timestamp")
            if type(answer["complete"]) is not bool or type(answer["changed"]) is not bool:
                raise TypeError("answer flags must be bools")
        for event in record["events"]:
            if not isinstance(event, dict):
                raise TypeError("event history entry must be a dict")
            _text(event["at"], "event timestamp")
            _text(event["kind"], "event kind")
        for source in record["sources"]:
            if not isinstance(source, dict):
                raise TypeError("source history entry must be a dict")
        first_event = record["events"][0] if record["events"] else {}
        first_source = record["sources"][0] if record["sources"] else {}
        record.setdefault("created_at", first_event.get("at"))
        record.setdefault("originating_agent", first_source.get("agent") or _AGENTS.get(first_source.get("kind")))
        record.setdefault("originating_run_id", first_source.get("run_id"))
        record.setdefault("introduced_in_revision", first_source.get("revision"))
        record.setdefault("customer_answer", record["answers"][-1]["text"] if record["answers"] else None)
        record.setdefault("answer_history", [
            {"answer": a["text"], "created_at": a["at"], "run_id": a.get("run_id"), "changed": a["changed"]}
            for a in record["answers"]
        ])
        record.setdefault("evidence", list(dict.fromkeys(
            s["source_quote"].strip() for s in record["sources"]
            if isinstance(s.get("source_quote"), str) and s["source_quote"].strip()
        )))
        resolutions = [e for e in record["events"] if e["kind"] == "resolved"]
        reopenings = [e for e in record["events"] if e["kind"] == "reopened"]
        record.setdefault("resolved_at", resolutions[-1]["at"] if resolutions else None)
        record.setdefault("resolution_reason", resolutions[-1].get("reason") if resolutions else None)
        record.setdefault("reopening_justification", reopenings[-1].get("reason") if reopenings else None)
        record.setdefault("new_reason", None)
        if not isinstance(record["answer_history"], list) or not isinstance(record["evidence"], list):
            raise TypeError("answer_history and evidence must be lists")
        for item in record["evidence"]:
            _text(item, "evidence")
    return result


def _question(question: dict, source: str) -> dict:
    if not isinstance(question, dict):
        raise TypeError("question must be a dict")
    agent_id = _text(question["id"], "question id")
    text = _text(question["text"], "question text")
    normalized = normalize_question(text)
    category = _category(question["category"]) if "category" in question else _infer_category(normalized)
    blocking = question.get("blocking") if source == "scope" else None
    if blocking is not None and type(blocking) is not bool:
        raise TypeError("blocking must be a bool or None")
    item_ids = question.get("source_item_ids", [])
    if not isinstance(item_ids, list):
        raise TypeError("source_item_ids must be a list")
    item_ids = [_text(item, "source item id") for item in item_ids]
    quote = question.get("source_quote")
    if quote is not None and not isinstance(quote, str):
        raise TypeError("source_quote must be a string or None")
    return {
        "text": text, "normalized": normalized, "category": category, "category_inferred": "category" not in question,
        "blocking": blocking,
        "source": {"kind": source, "agent": _AGENTS[source], "agent_id": agent_id, "source_item_ids": item_ids,
                   "source_quote": quote, "blocking": blocking},
    }


def _event(record: dict, at: str, kind: str, *, agent: str = "caller",
           run_id: str | None = None, revision: int | None = None, **details: object) -> None:
    record["events"].append({"at": at, "kind": kind, "agent": agent,
                             "run_id": run_id, "revision": revision, **details})


def _match(records: list[dict], question: dict) -> tuple[dict | None, str, list[str]]:
    candidates = [r for r in records if r["category"] == question["category"] or (
        r.get("legacy_scope_category") is True and question["category_inferred"]
        and _infer_category(normalize_question(r["question"])) == question["category"])]
    exact = [r for r in candidates if question["normalized"] in r["aliases"]]
    if len(exact) > 1:
        raise ValueError("ambiguous exact aliases")
    if exact:
        return exact[0], "exact", []
    core = _core(question["normalized"])
    fuzzy = [r for r in candidates if core and any(_core(alias) == core for alias in r["aliases"])]
    if len(fuzzy) == 1:
        return fuzzy[0], "fuzzy", []
    topic = _topic(question["normalized"], question["category"])
    topic_matches = [r for r in candidates if topic and any(_topic(alias, question["category"]) == topic
                                                             for alias in r["aliases"])]
    # Do not let a topic match break an ambiguity in the narrower fuzzy set.
    if not fuzzy and len(topic_matches) == 1:
        return topic_matches[0], "topic", []
    possible = [
        r["id"] for r in candidates
        if r in fuzzy or r in topic_matches or any(SequenceMatcher(None, question["normalized"], alias, autojunk=False).ratio() >= 0.8
                             for alias in r["aliases"])
    ]
    return None, "new", sorted(possible)


def _classify(record: dict, blocking: bool | None) -> None:
    # Conflicting source assessments are conservatively retained as blocking.
    if blocking is True or (blocking is False and record["blocking"] is None):
        record["blocking"] = blocking
    record["materiality"] = {True: "material", False: "non_critical", None: "unknown"}[record["blocking"]]
    record["priority"] = {True: "blocking", False: "optional", None: "important"}[record["blocking"]]


def _context(run_id: str | None, revision: int | None) -> None:
    if run_id is not None:
        _text(run_id, "run_id")
    if revision is not None:
        if type(revision) is not int:
            raise TypeError("revision must be an integer")
        if revision < 0:
            raise ValueError("revision must be nonnegative")


def _reopen(record: dict, reason: str, at: str, *, agent: str,
            run_id: str | None, revision: int | None) -> None:
    previous = record["status"]
    record["status"] = "reopened"
    record["reopening_justification"] = reason
    _event(record, at, "reopened", agent=agent, run_id=run_id, revision=revision,
           previous_status=previous, reason=reason)


def _resolve(record: dict, reason: str, at: str, *, agent: str = "caller",
             run_id: str | None, revision: int | None) -> None:
    previous = record["status"]
    record["status"] = "resolved"
    record["resolved_at"] = at
    record["resolution_reason"] = reason
    _event(record, at, "resolved", agent=agent, run_id=run_id, revision=revision,
           previous_status=previous, reason=reason)


def reconcile(
    lineage_id: str,
    records: list[dict],
    *,
    meeting_questions: list[dict],
    scope_questions: list[dict],
    at: datetime,
    resolutions: dict[str, str] | None = None,
    run_id: str | None = None,
    revision: int | None = None,
) -> tuple[list[dict], dict]:
    """Merge a revision; counts are question occurrences, not unique issues.

    ``resolutions`` maps IDs to explicit reasons. Decisions contain IDs and
    matching method only, never question/answer/quote content. A repeated
    answered or resolved question reopens only for new quoted evidence or a
    changed scope blocking assessment. Run context is optional only for
    standalone callers.
    """
    lineage_id = _text(lineage_id, "lineage_id")
    timestamp = _timestamp(at)
    _context(run_id, revision)
    result = _records(records, lineage_id)
    if not isinstance(meeting_questions, list) or not isinstance(scope_questions, list):
        raise TypeError("question collections must be lists")
    if resolutions is None:
        resolutions = {}
    if not isinstance(resolutions, dict):
        raise TypeError("resolutions must be a dict")
    counts = {"new": 0, "repeated": 0, "resolved": 0}
    decisions = []
    for record_id, reason in resolutions.items():
        record_id = _text(record_id, "resolution id")
        reason = _text(reason, "resolution reason")
        record = next((r for r in result if r["id"] == record_id), None)
        if record is None:
            raise ValueError("unknown resolution id")
        if record["status"] == "resolved":
            raise ValueError("clarification is already resolved")
        _resolve(record, reason, timestamp, run_id=run_id, revision=revision)
        counts["resolved"] += 1
        decisions.append({"decision": "resolved", "id": record_id})
    for source, questions in (("meeting", meeting_questions), ("scope", scope_questions)):
        for raw in questions:
            question = _question(raw, source)
            record, method, possible = _match(result, question)
            source_entry = question["source"]
            source_entry.update(at=timestamp, run_id=run_id, revision=revision)
            agent = source_entry["agent"]
            quote = source_entry["source_quote"]
            quote = quote.strip() if quote else None
            if record is None:
                record = {
                    "id": clarification_id(lineage_id, question["category"], question["text"]),
                    "lineage_id": lineage_id, "category": question["category"],
                    "question": question["text"], "aliases": [question["normalized"]],
                    "status": "open", "blocking": None, "materiality": "unknown", "priority": "important",
                    "created_at": timestamp, "resolved_at": None, "resolution_reason": None,
                    "reopening_justification": None, "originating_agent": agent, "originating_run_id": run_id,
                    "customer_answer": None, "evidence": [],
                    "new_reason": f"First reported by {agent} in revision {revision}; no prior record was a confident match.",
                    "introduced_in_revision": revision,
                    "answers": [], "answer_history": [], "events": [], "sources": [],
                }
                _event(record, timestamp, "opened", agent=agent, run_id=run_id, revision=revision)
                result.append(record)
                counts["new"] += 1
            else:
                counts["repeated"] += 1
                if question["normalized"] not in record["aliases"]:
                    record["aliases"].append(question["normalized"])
                previous_scope = next((s for s in reversed(record["sources"])
                                       if s.get("kind") == "scope" and s.get("blocking") is not None), None)
                changed_blocking = (source == "scope" and question["blocking"] is not None
                                    and question["blocking"] != (
                                        previous_scope["blocking"] if previous_scope else record["blocking"]))
                new_evidence = _new_evidence(record, quote)
                if record["status"] == "deferred":
                    reason = f"Deferred question re-emitted by {agent} (source question {source_entry['agent_id']})."
                    _reopen(record, reason, timestamp, agent=agent, run_id=run_id, revision=revision)
                elif record["status"] in {"answered", "resolved"} and (new_evidence or changed_blocking):
                    basis = "new source evidence" if new_evidence else "a changed blocking assessment"
                    reason = (
                        f"Re-emitted by {agent} with {basis}; owner review is required "
                        f"(source question {source_entry['agent_id']})."
                    )
                    _reopen(record, reason, timestamp, agent=agent, run_id=run_id, revision=revision)
                _event(record, timestamp, "repeated", agent=agent, run_id=run_id, revision=revision, match=method)
            _classify(record, question["blocking"])
            if _new_evidence(record, quote):
                record["evidence"].append(quote)
            record["sources"].append(source_entry)
            decisions.append({"decision": "new" if method == "new" else "repeated",
                              "id": record["id"], "match": method, "possible_duplicate_ids": possible})
    return result, {"counts": counts, "decisions": decisions}


def _find(records: list[dict], record_id: str) -> dict:
    record_id = _text(record_id, "record id")
    record = next((r for r in records if r["id"] == record_id), None)
    if record is None:
        raise ValueError("unknown clarification id")
    return record


def add_answer(records: list[dict], record_id: str, answer: str, *, complete: bool, at: datetime,
               run_id: str | None = None, revision: int | None = None) -> list[dict]:
    """Append a supplied answer. Changed text is flagged, not judged as fact.

    Partial answers remain open. A different answer reopens for review even
    when marked complete. A new customer answer is concrete evidence for
    reopening a resolved issue; an unchanged one is not.
    """
    answer = _text(answer, "answer")
    if type(complete) is not bool:
        raise TypeError("complete must be a bool")
    timestamp = _timestamp(at)
    _context(run_id, revision)
    result = _records(records)
    record = _find(result, record_id)
    previous_answer = record["answers"][-1]["text"] if record["answers"] else None
    changed = previous_answer is not None and previous_answer.strip().casefold() != answer.casefold()
    if record["status"] in {"resolved", "deferred"} and previous_answer is not None and not changed:
        raise ValueError("reopen the clarification before answering")
    reopened_now = False
    if changed or record["status"] in {"resolved", "deferred"}:
        reason = "Customer submitted a changed answer; review is required." if changed else (
            "Customer submitted new answer evidence; review is required.")
        _reopen(record, reason, timestamp, agent="Customer", run_id=run_id, revision=revision)
        reopened_now = True
    elif not complete and record["status"] == "answered":
        _reopen(record, "Customer submitted a partial answer; review is required.", timestamp,
                agent="Customer", run_id=run_id, revision=revision)
        reopened_now = True
    record["answers"].append({"at": timestamp, "text": answer, "complete": complete, "changed": changed,
                              "run_id": run_id, "revision": revision})
    record["answer_history"].append({"answer": answer, "created_at": timestamp, "run_id": run_id, "changed": changed})
    record["customer_answer"] = answer
    if complete and not reopened_now:
        record["status"] = "answered"
    _event(record, timestamp, "answer_added", agent="Customer", run_id=run_id, revision=revision,
           complete=complete, changed=changed)
    return result


def transition(records: list[dict], record_id: str, status: str, *, reason: str, at: datetime,
               evidence: str | None = None, blocking: bool | None = None,
               run_id: str | None = None, revision: int | None = None,
               actor: str = "caller") -> list[dict]:
    """Resolve, defer, or reopen; resolved issues need new evidence or assessment."""
    status = _text(status, "status")
    reason = _text(reason, "reason")
    timestamp = _timestamp(at)
    _context(run_id, revision)
    if evidence is not None:
        evidence = _text(evidence, "evidence")
    actor = _text(actor, "actor")
    if blocking is not None and type(blocking) is not bool:
        raise TypeError("blocking must be a bool or None")
    allowed = {
        "resolved": {"open", "answered", "deferred", "reopened"},
        "deferred": {"open", "answered", "reopened"},
        "reopened": {"resolved", "deferred", "answered"},
    }
    if status not in allowed:
        raise ValueError("unsupported transition")
    result = _records(records)
    record = _find(result, record_id)
    previous = record["status"]
    if previous not in allowed[status]:
        raise ValueError("invalid transition")
    if status != "reopened" and (evidence is not None or blocking is not None):
        raise ValueError("evidence and blocking are only accepted when reopening")
    if status == "reopened":
        new_evidence = _new_evidence(record, evidence)
        changed_blocking = blocking is not None and blocking != record["blocking"]
        if previous == "resolved" and not (new_evidence or changed_blocking):
            raise ValueError("reopening a resolved clarification requires new evidence or changed blocking")
        if new_evidence:
            record["evidence"].append(evidence)
        if blocking is not None:
            _classify(record, blocking)
        _reopen(record, reason, timestamp, agent=actor, run_id=run_id, revision=revision)
        if evidence is not None:
            record["events"][-1]["evidence"] = evidence
        if blocking is not None:
            record["events"][-1]["blocking_assessment"] = blocking
    elif status == "resolved":
        _resolve(record, reason, timestamp, agent=actor, run_id=run_id, revision=revision)
    else:
        record["status"] = status
        _event(record, timestamp, status, agent=actor, run_id=run_id, revision=revision,
               previous_status=previous, reason=reason)
    return result


def progress(previous: list[dict], current: list[dict]) -> dict:
    """Compare snapshots: newly completed answers and resolutions are progress.

    Deferred and answered issues remain unresolved. New questions and partial
    or changed answers alone are not progress. A stall requires material
    unresolved work in both snapshots; a first round alone cannot be stalled.
    """
    before = _records(previous)
    after = _records(current)
    if len({r["lineage_id"] for r in before + after}) > 1:
        raise ValueError("snapshots must belong to one lineage")
    old = {r["id"]: r for r in before}
    new = {r["id"]: r for r in after}
    if not old.keys() <= new.keys():
        raise ValueError("current snapshot must preserve previous records")
    for record_id, prior in old.items():
        now = new[record_id]
        for field in ("answers", "answer_history", "events", "sources", "evidence"):
            if now[field][:len(prior[field])] != prior[field]:
                raise ValueError("history must be append-only")
    unresolved_before = {r["id"] for r in before if r["materiality"] == "material" and r["status"] != "resolved"}
    unresolved_after = {r["id"] for r in after if r["materiality"] == "material" and r["status"] != "resolved"}
    resolved = sorted(i for i in unresolved_before if new[i]["status"] == "resolved")
    answered = sorted(
        i for i in unresolved_before - set(resolved)
        if new[i]["status"] == "answered"
        and old[i]["status"] != "answered"
        and any(a["complete"] for a in new[i]["answers"][len(old[i]["answers"]):])
    )
    meaningful = bool(resolved or answered)
    return {"unresolved_material": len(unresolved_after), "resolved_ids": resolved,
            "newly_answered_ids": answered, "meaningful_progress": meaningful,
            "stalled": bool(unresolved_before and unresolved_after and not meaningful)}


def reconcile_revision(
    lineage_id: str,
    run_id: str,
    revision: int,
    prior_records: list[dict],
    submitted_answers: list[dict],
    questions: list[dict],
    *,
    at: datetime,
    resolutions: dict[str, str] | None = None,
) -> tuple[list[dict], dict]:
    """Reconcile a run revision and return records and content-free metrics.

    Questions have ``origin`` (``meeting`` or ``scope``), the agent's question
    ``id`` and ``text``, and optionally ``category`` and the source-schema
    fields. Missing categories are inferred conservatively from wording.
    Answers have ``clarification_id``, ``answer``, and optional boolean
    ``complete`` (defaults to False: completeness must not be invented).
    Resolution IDs map to explicit reasons. An answered or resolved question
    re-emitted with the same evidence retains its lifecycle status and is
    recorded as a repeat; new quoted evidence or a changed scope blocking
    assessment reopens it with an explicit reason.
    Partial answers remain unresolved, and changed customer answers reopen
    for review.

    Records contain stable ``id``, ``lineage_id``, original ``question``,
    ``category``, normalized ``aliases``, ``blocking`` (bool or None),
    ``materiality``, ``priority``, ``status``, and append-only ``answers``,
    ``events`` and ``sources``. New events and sources carry ``agent``,
    ``run_id``, ``revision`` and UTC timestamps; source quotes and answers
    remain only in the records. Unknown materiality stays ``unknown`` even
    though callers may need to extend their UI type to represent it.
    Histories and IDs must be preserved when persisting a subsequent revision.
    Results are independent copies and no clock or external state is read.
    """
    lineage_id = _text(lineage_id, "lineage_id")
    run_id = _text(run_id, "run_id")
    if type(revision) is not int:
        raise TypeError("revision must be an integer")
    if revision < 0:
        raise ValueError("revision must be nonnegative")
    _timestamp(at)
    before = _records(prior_records, lineage_id)
    if not isinstance(submitted_answers, list) or not isinstance(questions, list):
        raise TypeError("submitted_answers and questions must be lists")
    by_origin: dict[str, list[dict]] = {"meeting": [], "scope": []}
    for question in questions:
        if not isinstance(question, dict):
            raise TypeError("question must be a dict")
        origin = question.get("origin")
        if not isinstance(origin, str):
            raise TypeError("question origin must be a string")
        if origin not in by_origin:
            raise ValueError("unsupported question origin")
        by_origin[origin].append(question)
    result = before
    submitted_ids = set()
    for submission in submitted_answers:
        if not isinstance(submission, dict):
            raise TypeError("answer submission must be a dict")
        record_id = _text(submission["clarification_id"], "clarification_id")
        if record_id in submitted_ids:
            raise ValueError("one answer per clarification per revision")
        submitted_ids.add(record_id)
        result = add_answer(result, record_id, submission["answer"],
                            complete=submission.get("complete", False), at=at, run_id=run_id, revision=revision)
    result, report = reconcile(lineage_id, result, meeting_questions=by_origin["meeting"],
                               scope_questions=by_origin["scope"], at=at, resolutions=resolutions,
                               run_id=run_id, revision=revision)
    report["progress"] = progress(before, result)
    return result, report

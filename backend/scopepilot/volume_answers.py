"""Checks for explicitly confirmed, unambiguous concurrency and meeting quotas."""
from __future__ import annotations

import re

# Do not equate registered users with concurrency or a yearly count with a monthly one.
_COUNT = r"(?<![\d.,+−-])(?P<count>\d+(?:[ \u00a0\u202f]\d{3})*)(?![\d.,])\s+"
_MEASURES = {
    "concurrent_users": re.compile(
        _COUNT + r"(?:(?:active )?concurrent (?:active )?users|samtidige (?:aktive )?brukere)\b",
        re.IGNORECASE,
    ),
    "monthly_meetings": re.compile(
        _COUNT + r"(?:(?:monthly (?:customer )?meetings|månedlige (?:kunde)?møter)"
        r"|(?:(?:customer )?meetings|kundemøter|møter)\s+(?:per|each|a)\s+(?:month|måned))\b",
        re.IGNORECASE,
    ),
}
_RANGE_PREFIX = re.compile(r"\d\s*(?:[-–—/]|to\b|til\b|or\b|eller\b|and\b|og\b)\s*$", re.IGNORECASE)
_NEGATED = re.compile(r"\b(?:not|ikke|instead of|rather than|i stedet for)\s*$", re.IGNORECASE)


def _counts(text: str, field: str) -> set[int]:
    return {
        int(re.sub(r"\s+", "", m["count"]))
        for m in _MEASURES[field].finditer(text)
        if not _RANGE_PREFIX.search(text[max(0, m.start() - 24):m.start()])
        and not _NEGATED.search(text[max(0, m.start() - 24):m.start()])
    }


def confirmed_volumes(context: dict) -> list[dict]:
    submitted = {row.get("clarification_id"): row for row in context.get("submitted_customer_answers", [])}
    facts = []
    for record in context.get("previous_customer_questions_and_answers", []):
        if record.get("category") != "volume":
            continue
        record_id = record["id"]
        if record_id in submitted:
            candidate = submitted[record_id]
            answer = candidate.get("answer", "")
        elif record.get("status") in {"answered", "resolved"} and record.get("answers"):
            candidate = record["answers"][-1]
            answer = candidate.get("text", "")
        else:
            continue
        if candidate.get("complete") is not True:
            continue
        measurements = {field: _counts(answer, field) for field in _MEASURES}
        explicit = {field: next(iter(values)) for field, values in measurements.items() if len(values) == 1}
        if explicit:
            facts.append({"clarification_id": record_id, **explicit})
    return facts


def scope_volume_conflicts(scope: dict, confirmed: list[dict]) -> tuple[list[str], list[str]]:
    requirements = [
        row.get("text", "")
        for field in ("functional_requirements", "non_functional_requirements")
        for row in scope.get(field, [])
    ]
    other = [scope.get("project_overview") or "", scope.get("summary") or ""]
    other.extend(row.get("text", "") for row in scope.get("assumptions", []))
    problems = []
    affected = set()
    labels = {"concurrent_users": "concurrent users", "monthly_meetings": "customer meetings per month"}
    for field, label in labels.items():
        sources = [row for row in confirmed if field in row]
        if not sources:
            continue
        expected = {row[field] for row in sources}
        actual = set().union(*(_counts(text, field) for text in requirements))
        related = actual | set().union(*(_counts(text, field) for text in other))
        if len(expected) == 1 and actual == related == expected:
            continue
        affected.update(row["clarification_id"] for row in sources)
        prompt = ", ".join(map(str, sorted(expected)))
        seen = ", ".join(map(str, sorted(related))) or "no matching count"
        problems.append(
            f"Confirmed volume and project scope disagree for {label}: confirmed {prompt}; "
            f"scope shows {seen}. Verify the confirmed value appears in the requirements before estimating."
        )
    return problems, sorted(affected)

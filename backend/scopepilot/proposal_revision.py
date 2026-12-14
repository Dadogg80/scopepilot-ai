"""Bounded editorial corrections; scope and commercial terms cannot be edited here."""

import hashlib
import json
import re


# Both labels name the same service. Updating a figure, commitment, delivery date,
# scope item or promise is outside this path, even if the model calls it wording.
EDITORIAL_TERMS = {"Resent": "Resend", "Postgres SQL": "PostgreSQL"}


def correction_preview(request: dict, selected_terms: list[str]) -> tuple[str, list[dict], dict]:
    original = request["draft"]
    draft = {**original, "scope_deliverables": list(original["scope_deliverables"])}
    changes = []

    def correct(text: str, location: str) -> str:
        after = text
        for old, new in EDITORIAL_TERMS.items():
            if old in selected_terms:
                after = re.sub(r"\b" + re.escape(old) + r"\b", new, after)
        if after != text:
            changes.append({"location": location, "before": text, "after": after})
        return after

    draft["summary"] = correct(draft["summary"], "Summary")
    for index, text in enumerate(draft["scope_deliverables"]):
        draft["scope_deliverables"][index] = correct(text, f"Deliverable {index + 1}")
    # Bind the explicit save to the exact source, terms and displayed edits.
    basis = [request["id"], request["status"], request["document_sha256"], request["valid_until"], changes]
    digest = hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return digest, changes, draft


def implementation_checklist(request: dict, confirmed_requirement: dict | None = None) -> dict:
    """Traceable starting points, not additional requirements or a deployment plan."""
    return {
        "proposal_version": request["version"],
        "tasks": [{
            "source": (
                f"Approved proposal v{request['version']}, Requirement {confirmed_requirement['id']}"
                if confirmed_requirement and text == confirmed_requirement["text"]
                else f"Approved proposal v{request['version']}, Scope item {index}"
            ),
            "title": text,
            "acceptance": "Demonstrate this deliverable using a synthetic example and record the evidence.",
        } for index, text in enumerate(request["deliverables"], start=1)],
    }

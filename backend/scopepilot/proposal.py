"""The customer proposal: what goes to the agent, and what may come out of it.

The agent only gets the Public Proposal DTO, built here from a whitelist. The
document is rendered from the template, and everything the code already knows
(names, dates, exclusions, assumptions) is taken from the DTO, not the agent.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from . import mockdata

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"
# What the agent gets. The other fields are only rendered, by code.
AGENT_FIELDS = (
    "project_name", "customer_name", "date", "valid_until", "proposal_version",
    "requirements", "exclusions", "assumptions", "timeline", "price",
)
COMPANY_FIELDS = (
    "company_name", "company_address", "company_org_no", "reference_person",
    "signatory_name", "signatory_role", "signatory_email",
)
ROLE_NAMES = {
    "senior": "Senior developer", "mid": "Developer", "junior": "Junior developer",
    "designer": "Designer", "tester": "Tester", "pm": "Project manager",
}
_QUOTE_CURRENCY = r"(?<![a-z])(?:EUR|NOK|SEK|DKK|GBP|USD|CHF|CAD|AUD|€|£|\$)(?![a-z])"
_QUOTE_MONEY = re.compile(
    rf"(?P<first>{_QUOTE_CURRENCY})\s*(?P<prefix_amount>\d+(?:\.\d+)?)|"
    rf"(?<![\d.,])(?P<suffix_amount>\d+(?:\.\d+)?)\s*(?P<last>{_QUOTE_CURRENCY})",
    re.IGNORECASE,
)
_CURRENCY_SYMBOLS = {"€": "EUR", "£": "GBP", "$": "USD"}

# Actual disclosure language remains forbidden. Product terminology is checked
# separately against the customer-facing requirements in the DTO.
FORBIDDEN = re.compile(
    r"\b(?:our\s+|the\s+)?(?:internal|actual|current|confidential)\s+"
    r"(?:(?:delivery|employee)\s+)?costs?\b|"
    r"\b(?:our\s+|the\s+)?(?:internal|actual|current|confidential)\s+"
    r"(?:(?:profit|gross)\s+)?margins?\b|"
    r"\b(?:(?:[a-z][\w-]*['’]s)\s+)?(?:our\s+)?"
    r"(?:internal|actual|confidential)\s+(?:hourly\s+)?rates?\b|"
    r"\b(?:confidential|private|internal)\s+(?:employee\s+)?"
    r"(?:compensation|salar(?:y|ies)|pay)\b|"
    r"\b(?:internal|confidential)\s+(?:risk\s+)?(?:findings?|assessments?)\b|"
    r"\b(?:private|internal)\s+(?:effort|man[- ]?hour)\s+estimates?\b|"
    r"\binternal\s+(?:note|plan|effort|review)\b|"
    r"\b(?:buffers?|contingency|discounts?|ip fee|man[- ]?hours?)\b|"
    r"\b\d+(?:\.\d+)?\s*(?:h|hours?)\b",
    re.IGNORECASE,
)
_CUSTOMER_FEATURE_TERMS = re.compile(
    r"\b(costs?|margins?|risks?|salar(?:y|ies)|financial report(?:ing|s)?|hourly|rates?|findings?)\b",
    re.IGNORECASE,
)
# A requirement authorizes terminology in a local description of product
# functionality, not every occurrence of a financial word in the offer.
_FEATURE_PHRASES = {
    "cost": r"\bcost management with (?:fixed )?monthly costs? per (?:person|employee|resource|team member)\b|"
            r"\bcost (?:management|tracking|calculations?|allocation|reporting|data|records?)\b|"
            r"\bcost (?:allocation|distribution) (?:method|logic|rules)\b|"
            r"\b(?:manage|track|calculate|allocate|record|configure|register|monitor|view) (?:monthly |employee |project |their own )?costs?\b|"
            r"\bmonthly (?:employee )?cost (?:configuration|management|allocation)\b|"
            r"\b(?:distribute|distributing|allocate|allocating) (?:a person's |each person's )?"
            r"(?:fixed )?monthly costs? (?:across|between|to) (?:multiple )?projects\b",
    "margin": r"\b(?:profit |target |gross )?margin (?:calculations?|configuration|management|tracking|settings)\b|"
              r"\b(?:calculate|configure|manage|set|track) (?:profit |target |gross )?margins?\b|"
              r"\bconfigurable (?:profit |target |gross )?margins?\b",
    "risk": r"\brisk (?:management|tracking|assessments?|analys[ei]s)\b|\b(?:track|manage|assess|monitor) (?:their own )?risks?\b",
    "salary": r"\bsalary (?:administration|management|calculations?|configuration)\b|"
              r"\b(?:administer|manage|calculate|configure|record) salar(?:y|ies)\b",
    "financial_reporting": r"\bfinancial report(?:ing|s)?\b",
    "rate": r"\b(?:configurable|role[- ]based|customer[- ]configured) (?:hourly )?(?:billing |sales )?rates?\b|"
            r"\b(?:configure|define|set|manage|assign) (?:role[- ]based )?(?:hourly )?(?:billing |sales )?rates?\b",
}
_FEATURE_PATTERNS = {key: re.compile(pattern, re.IGNORECASE) for key, pattern in _FEATURE_PHRASES.items()}
# Only explicit product actions followed by a bounded vocabulary of data fields
# can authorize coordinated lists. Never extend a match into arbitrary prose.
_FEATURE_LIST_ITEM = (
    r"(?:company (?:info|information|data)|team (?:members|resources)|teams|employees|roles|"
    r"competencies|skills|availability|capacity|transcripts|user profiles|technical components|offers|approvals|"
    r"(?:(?:fixed )?monthly |employee |personnel |project |resource )?costs?|"
    r"(?:role[- ]based )?sales prices|prices|pricing|coverage ratio|contribution margin|"
    r"(?:project |target |profit |gross )?margins?|"
    r"risk (?:management|assessments?|analys[ei]s)|salar(?:y|ies)|financial report(?:ing|s)?|"
    r"(?:role[- ]based )?(?:hourly )?(?:billing |sales )?rates?)"
)
_FEATURE_LIST_SEPARATOR = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+)"


def _field_list(item: str) -> str:
    return item + r"\b(?:" + _FEATURE_LIST_SEPARATOR + item + r"\b)+"


_FEATURE_LIST = re.compile(
    r"\b(?:calculat(?:e|es|ing)|manag(?:e|es|ing)|configur(?:e|es|ing)|"
    r"track(?:s|ing)?|record(?:s|ing)?|register(?:s|ing)?|monitor(?:s|ing)?|"
    r"stor(?:e|es|ing)|collect(?:s|ing)?|maintain(?:s|ing)?|"
    r"with their own|configuration of)\s+(?:their(?: own)?\s+)?" + _field_list(_FEATURE_LIST_ITEM),
    re.IGNORECASE,
)
# Monitoring descriptions authorize individual dashboard field labels only.
# The subject and fields are bounded so a mention of a dashboard cannot bless
# nearby free text, seller-specific values, or a separate disclosure.
_DASHBOARD_FIELD = (
    r"(?:(?:estimated )?(?:hours|effort)|progress|(?:project )?costs?|(?:sales )?prices|pricing|"
    r"(?:project |profit |gross )?margins?|coverage ratio|"
    r"(?:system|platform) (?:health|status|diagnostics))"
)
_DASHBOARD_FIELDS = re.compile(
    r"\b(?:monitor|view|track|display)\s+project\s+"
    r"(?:overview|progress|status|finances|financials|financial (?:performance|metrics|overview)|"
    r"metrics|economics|performance|profitability)\s+(?:with|including|using)\s+"
    + _field_list(_DASHBOARD_FIELD),
    re.IGNORECASE,
)
# A default product setting is not the seller's actual margin. The only
# numeric exception is an explicitly grounded, identically worded default.
_DEFAULT_TARGET_MARGIN = re.compile(
    r"\bdefault target margin of (?:100|[1-9]?[0-9])\s*%",
    re.IGNORECASE,
)
_FEATURE_CLAIM = re.compile(
    r"\d|\b(?:our|vendor['’]s|supplier['’]s)\s+(?:\w+\s+){0,3}"
    r"(?:costs?|margins?|risks?|salar(?:y|ies)|rates?|findings?)\b",
    re.IGNORECASE,
)

# These are product capabilities, not the supplier's actual financial data.
# Only rephrase recognisable capability clauses, preserving the actual scope.
_PUBLIC_CAPABILITY_ALIASES = tuple((re.compile(pattern, re.IGNORECASE), replacement) for pattern, replacement in (
    (r"\bfixed monthly costs, hourly rates, and target margin\b",
     "fixed monthly expense settings, billing settings per hour, and target profitability settings"),
    (r"\binternal (?:fixed monthly cost|fixed monthly costs) follows the person\b",
     "fixed monthly expense settings belong to each person"),
    (r"\ban? internal cost overview with traceability\b", "a restricted financial overview with traceability"),
    (r"\bseparate hourly rates\b", "separate billing settings per hour"),
    (r"\bshow clear new build estimates rather than unjustified discounts\b", "show clear new-build estimates when reuse is not confirmed"),
))
_INTERNAL_ALLOCATION_EXCLUSION = re.compile(
    r"(?:No internal cost distribution between projects included in this delivery|"
    r"Distribution of (?:internal )?fixed monthly cost between projects is out of scope"
    r"(?: and must be shown as a separate decision, not guessed or used in pricing)?)\.?",
    re.IGNORECASE,
)
_OFFER_PUBLIC_BOUNDARY = re.compile(
    r"(Offer must be professional with deliveries and prices); internal costs or margin calculations are not included in customer offers\.?",
    re.IGNORECASE,
)
_SUPPLIER_FINANCIAL_CONTEXT = re.compile(
    r"\d|\b(?:our|supplier['’]s|vendor['’]s|actual|confidential|current)\b", re.IGNORECASE,
)


def public_scope_text(text: str) -> str:
    """Project known clauses into public language without removing source scope.

    Keep unknown wording unchanged so validation can flag it. In particular, a
    number or language about the supplier makes a clause ineligible even if
    it also uses one of the recognised capability names.
    """
    if _INTERNAL_ALLOCATION_EXCLUSION.fullmatch(text.strip()):
        return "Allocation of fixed monthly expenses across projects is excluded from this delivery."
    if match := _OFFER_PUBLIC_BOUNDARY.fullmatch(text.strip()):
        return match[1] + "."
    if _SUPPLIER_FINANCIAL_CONTEXT.search(text):
        return text
    for pattern, replacement in _PUBLIC_CAPABILITY_ALIASES:
        text = pattern.sub(replacement, text)
    return text


def _feature_concept(term: str) -> str:
    term = term.casefold()
    if term.startswith("cost"):
        return "cost"
    if term.startswith("margin"):
        return "margin"
    if term.startswith("risk"):
        return "risk"
    if term.startswith("salar"):
        return "salary"
    if term.startswith("financial report"):
        return "financial_reporting"
    if term in {"hourly", "rate", "rates"}:
        return "rate"
    return "finding"


def _feature_spans(line: str) -> list[tuple[str, int, int]]:
    spans = [(concept, phrase.start(), phrase.end())
             for concept, pattern in _FEATURE_PATTERNS.items() for phrase in pattern.finditer(line)]
    for phrase in (*_FEATURE_LIST.finditer(line), *_DASHBOARD_FIELDS.finditer(line)):
        for term in _CUSTOMER_FEATURE_TERMS.finditer(line, phrase.start(), phrase.end()):
            concept = _feature_concept(term[0])
            if concept in _FEATURE_PATTERNS:
                spans.append((concept, term.start(), term.end()))
    return spans


def _default_settings(line: str):
    """Only a default explicitly attached to product functionality may be numeric."""
    subject = r"\b(?:(?:the )?(?:system|application|product|platform|software|module)|users|companies|customers)(?: can| shall| must)?\s+"
    for match in _DEFAULT_TARGET_MARGIN.finditer(line):
        prefix = line[:match.start()]
        if re.search(subject + r"(?:supports?|provides?|configures?|sets?)\s+(?:a\s+)?(?:configurable\s+)?$", prefix, re.IGNORECASE):
            yield match
        elif any(re.search(subject + "$", prefix[:phrase.start()], re.IGNORECASE)
                 and re.fullmatch(r"\s+with (?:a )?", prefix[phrase.end():], re.IGNORECASE)
                 for phrase in _FEATURE_LIST.finditer(prefix)):
            yield match


def _functional_wording_problems(document: str, requirements: list[str]) -> list[str]:
    basis = [requirement for requirement in requirements if isinstance(requirement, str)]
    grounded = {concept for requirement in basis for concept, _, _ in _feature_spans(requirement)}
    defaults = {match[0].casefold() for requirement in basis
                for match in _default_settings(requirement)}
    problems = []
    for line in document.splitlines():
        spans = _feature_spans(line)
        # Mask only approved numeric settings for the existing claim check.
        # Global amount, forbidden language, date and employee checks still run.
        claim_text = line
        allowed_defaults = [default for default in _default_settings(line)
                            if default[0].casefold() in defaults]
        for default in reversed(allowed_defaults):
            spans.append(("margin", default.start(), default.end()))
            claim_text = claim_text[:default.start()] + re.sub(r"\d", " ", default[0]) + claim_text[default.end():]
        line_claim = _FEATURE_CLAIM.search(claim_text)
        for match in _CUSTOMER_FEATURE_TERMS.finditer(line):
            concept = _feature_concept(match[0])
            local = any(key == concept and start <= match.start() and end >= match.end()
                        for key, start, end in spans)
            authorized = concept in grounded or (concept == "margin" and any(
                default.start() <= match.start() and default.end() >= match.end()
                for default in allowed_defaults))
            if not authorized or not local or line_claim:
                problems.append(f"unsupported functional wording: {match[0]!r}")
    return problems


class ProposalError(ValueError):
    """Unusable proposal input. Safe to print."""


def week_of(day: str, start: str) -> int:
    """Calendar week number of a date, counting the start week as week 1."""
    first = date.fromisoformat(start)
    monday = first - timedelta(days=first.weekday())
    return (date.fromisoformat(day) - monday).days // 7 + 1


def milestone_rows(phases: list[dict], start: str | None, end: str | None) -> list[dict]:
    """One row per phase, computed from its dates, not from the agent's week counts.

    A phase that spans the whole project next to other phases (such as "Delivery"
    or project management) is not a milestone and is left out.
    """
    if not start or not end:
        return []
    partial = [p for p in phases if (p["start_date"], p["end_date"]) != (start, end)]
    rows = [
        {
            "activity": phase["name"],
            "week": week_of(phase["start_date"], start),
            "duration_weeks": week_of(phase["end_date"], start) - week_of(phase["start_date"], start) + 1,
        }
        for phase in partial or phases
    ]
    return sorted(rows, key=lambda row: row["week"])


def dated_phases(phases: list[dict], assignments: list) -> list[dict]:
    """Set each phase's start and end from the assignments of its tasks."""
    by_task: dict[str, list[dict]] = {}
    for item in assignments:
        if isinstance(item, dict):
            by_task.setdefault(item.get("task_id"), []).append(item)
    dated = []
    for phase in phases:
        items = [a for task in phase.get("task_ids", []) for a in by_task.get(task, [])]
        if items:
            phase = {**phase, "start_date": min(a["start_date"] for a in items), "end_date": max(a["end_date"] for a in items)}
        dated.append(phase)
    return dated


def display_name(name: str) -> str:
    """Capitalise a name typed in lower case. Anything else is kept as given."""
    return " ".join(word[:1].upper() + word[1:] for word in name.split()) if name.islower() else name


def team_shares(assignments: list) -> list[dict]:
    """Each role's share of the total work, in whole percent that sum to 100."""
    hours: dict[str, int] = {}
    for item in assignments:
        if isinstance(item, dict):
            role = ROLE_NAMES.get(item["role"], item["role"])
            hours[role] = hours.get(role, 0) + item["hours"]
    total = sum(hours.values())
    if not total:
        return []
    shares = {role: value * 100 // total for role, value in hours.items()}
    remainder_first = sorted(hours, key=lambda role: hours[role] * 100 % total, reverse=True)
    for role in remainder_first[: 100 - sum(shares.values())]:
        shares[role] += 1
    return [{"role": role, "allocation": share} for role, share in shares.items()]


def weeks(count: int) -> str:
    return f"{count} week" if count == 1 else f"{count} weeks"


def build_dto(
    scope: dict,
    resource_plan: dict | None,
    pricing: dict,
    *,
    project_name: str,
    customer_name: str,
    today: date,
    version: str = "1",
    project_id: str = "",
    preserve_requirement_text: str | None = None,
) -> dict:
    """Copy exactly the customer-facing fields. Nothing else may be added here."""
    requirements = scope.get("functional_requirements", []) + scope.get("non_functional_requirements", [])
    plan = resource_plan or {}
    timeline = plan.get("timeline") or {}
    profile = mockdata.company_profile()
    payment = profile["payment_terms"]
    if sum(item["pct"] for item in payment["milestones"]) != 100:
        raise ProposalError("The payment percentages in the company profile must sum to 100")

    start, end = timeline.get("start_date"), timeline.get("end_date")
    return {
        "project_name": display_name(project_name),
        "customer_name": customer_name,
        "date": today.isoformat(),
        "valid_until": (today + timedelta(days=profile["validity_days"])).isoformat(),
        "proposal_version": version,
        "requirements": [item["text"] if item["text"] == preserve_requirement_text else public_scope_text(item["text"])
                         for item in requirements],
        "exclusions": [public_scope_text(item["text"]) for item in scope.get("out_of_scope", [])],
        "assumptions": [item["text"] for item in scope.get("assumptions", [])],
        "timeline": {
            "start_date": timeline.get("start_date"),
            "end_date": timeline.get("end_date"),
            "status": "preliminary",
        },
        "price": {"currency": pricing["currency"], "total_price": pricing["total_price"], "vat": "excluded"},
        "project_id": project_id or "P-1",
        "customer_obligations": profile["customer_obligations"],
        "team": team_shares(plan.get("assignments", [])),
        "milestones": milestone_rows(dated_phases(plan.get("phases", []), plan.get("assignments", [])), start, end),
        "total_weeks": week_of(end, start) if start and end else None,
        "payment_terms": payment,
        "vat_note": profile["vat_note"],
        "kickoff_duration": profile["kickoff_duration"],
        "postsupport_duration": profile["postsupport_duration"],
        "company": {key: profile[key] for key in COMPANY_FIELDS},
    }


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) or "- None"


def draft_from_public_basis(dto: dict) -> dict:
    """Build a neutral draft from saved scope and pricing, not blocked model prose."""
    price = dto["price"]
    return {
        "status": "draft",
        "warnings": [],
        "summary": "This proposal describes the project scope and delivery terms.",
        "scope_deliverables": list(dto["requirements"]),
        "price_total": price["total_price"],
        "price": f"{price['currency']} {price['total_price']}, excluding VAT.",
        "timeline": "Preliminary, as stated in the proposal.",
    }


def team_rows(team: list[dict]) -> str:
    return "\n".join(f"| {row['role']} | {row['allocation']} % |" for row in team) or "| To be confirmed | |"


def render(draft: dict, dto: dict) -> str:
    """The sections of templates/proposal-template.md, with the price as option A.

    Built in code because the template holds instructions next to its fields.
    Appendix A and hours are left out: the customer is not shown effort.
    """
    company, price, payment = dto["company"], dto["price"], dto["payment_terms"]
    milestones = "\n".join(
        f"| {row['activity']} | {weeks(row['duration_weeks'])} | Week {row['week']} |" for row in dto["milestones"]
    ) or "| To be confirmed | | |"
    end_week = f"Week {dto['total_weeks']}" if dto["total_weeks"] else "To be confirmed"
    delivery = dto["timeline"]["end_date"] or "to be confirmed"
    payments = "\n".join(f"- {item['pct']} %: {item['trigger']}" for item in payment["milestones"])
    sections = [
        f"**{company['company_name']}** · {company['company_address']} · {company['company_org_no']}  \n"
        f"**Offer for {dto['customer_name']}: {dto['project_name']}**  \n"
        f"Date: {dto['date']} | Our reference: {company['reference_person']} | "
        f"Proposal version: {dto['proposal_version']} | Valid until: {dto['valid_until']} | "
        f"Project ID: {dto['project_id']}",
        f"## 1. Introduction\nThank you for the opportunity to make this offer to {dto['customer_name']}.",
        f"## 2. Project overview\nProject ID {dto['project_id']}, {dto['project_name']}.\n\n{draft['summary']}",
        f"## 3. Scope\n{bullets(draft['scope_deliverables'])}",
        f"## 4. Exclusions\n{bullets(dto['exclusions'])}",
        f"## 5. Assumptions\n{bullets(dto['assumptions'])}",
        f"## 6. Customer obligations\n{bullets(dto['customer_obligations'])}",
        f"## 7. Team and resources\n| Role | Share of the work |\n| --- | --- |\n{team_rows(dto['team'])}",
        "## 8. Timeline and milestones\n| Activity | Estimated duration | Time from project start |\n"
        f"| --- | --- | --- |\n| Kickoff | {dto['kickoff_duration']} | Immediate |\n{milestones}\n"
        f"| Final delivery and post-support | {dto['postsupport_duration']} | {end_week} |\n\n"
        f"Estimated delivery date: {delivery}. The timeline is preliminary.",
        f"## 9. Price\n| Item | Total |\n| --- | --- |\n| Fixed price | {price['currency']} {price['total_price']} |\n\n"
        f"All prices are in {price['currency']} and exclude VAT. {dto['vat_note']}",
        f"## 10. Payment terms\n{payments}\n\nInvoices are payable within {payment['payment_days']} days net.",
        f"## 11. Validity\nThis offer is valid until {dto['valid_until']}.",
        "## 12. Terms and appendices\nSubject to our Standard Terms of Sale for Software Development Services "
        "(App. 1) and Code of Conduct (App. 2). App. 3 Process steps; App. 4 Delivery plan.",
        f"## 13. Confidentiality\nThis document is the property of {company['company_name']} and confidential; "
        "not to be disclosed to third parties without written permission.",
        f"## Signature\nOn behalf of {company['company_name']}: Name {company['signatory_name']}, "
        f"Role {company['signatory_role']}, Email {company['signatory_email']}, Date ________",
    ]
    return "\n\n".join(sections) + "\n"


def disclosure_problems(document: str, dto: dict, pricing: dict) -> list[str]:
    """Internal information or unapproved figures in the rendered text."""
    problems = [f"forbidden wording: {match[0]!r}" for match in FORBIDDEN.finditer(document)]
    problems.extend(_functional_wording_problems(document, dto.get("requirements", [])))

    plain = re.sub(r"(?<=\d)[, ](?=\d{3}\b)", "", document)
    total = dto["price"]["total_price"]

    for name, value in pricing.items():
        if name != "total_price" and re.fullmatch(r"\d+\.\d\d", str(value)) and float(value):
            if value != total and re.search(rf"(?<![\d.]){re.escape(value)}(?!\d)", plain):
                problems.append(f"internal amount ({name})")
    currency = dto["price"]["currency"]
    for match in _QUOTE_MONEY.finditer(plain):
        code = (match["first"] or match["last"]).upper()
        if _CURRENCY_SYMBOLS.get(code, code) != currency:
            problems.append(f"currency other than the approved price: {code}")
    monetary_amounts = [match["prefix_amount"] or match["suffix_amount"] for match in _QUOTE_MONEY.finditer(plain)]
    amounts = re.findall(r"(?<![\d.-])\d+\.\d\d(?![\d.])", plain)
    for amount in dict.fromkeys(monetary_amounts + amounts):
        if amount != total:
            problems.append(f"amount other than the price: {amount}")

    dates = {dto["date"], dto["valid_until"], dto["timeline"]["start_date"], dto["timeline"]["end_date"]}
    problems += [f"date not in the basis: {d}" for d in re.findall(r"\d{4}-\d\d-\d\d", document) if d not in dates]

    for person in mockdata.team_availability()["people"]:
        if person["name"].lower() in document.lower():
            problems.append("an employee name")
    return problems


def check_draft(draft: dict, dto: dict, pricing: dict) -> tuple[str | None, list[str]]:
    """Return the rendered document and no problems, or no document and the reasons."""
    problems = []
    if draft.get("status") != "draft":
        problems.append("the agent marked the draft as blocked")
    # A warning means the agent received something it should not have.
    problems += [f"agent warning: {warning.get('text')}" for warning in draft.get("warnings", [])]
    total = dto["price"]["total_price"]
    if draft.get("price_total") != total:
        problems.append(f"price_total is {draft.get('price_total')!r}, the approved price is {total!r}")
    if total not in re.sub(r"(?<=\d),(?=\d{3}\b)", "", draft.get("price", "")):
        problems.append("the price sentence does not state the approved price")
    if not draft.get("summary") or not draft.get("scope_deliverables"):
        problems.append("the summary or the deliverables are empty")
    for field, key in (("version", "proposal_version"), ("valid_until", "valid_until"),
                       ("customer_name", "customer_name"), ("project_name", "project_name")):
        draft[field] = dto[key]  # the approval record relies on these
    if problems:
        return None, problems

    document = render(draft, dto)
    problems = disclosure_problems(document, dto, pricing)
    return (None, problems) if problems else (document, [])

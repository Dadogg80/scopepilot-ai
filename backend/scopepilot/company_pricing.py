"""Private, immutable company pricing basis. No runtime write or model authority."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Mapping

from .config import setting

_ROLES = {"senior", "mid", "junior", "designer", "tester", "pm"}
_VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z")
_AMOUNT = re.compile(r"(?:0|[1-9][0-9]{0,7})(?:\.[0-9]{1,2})?\Z")


class CompanyPricingUnavailable(RuntimeError):
    """Safe to report without including private amounts, files or config."""


@dataclass(frozen=True)
class CompanyBasis:
    version: str
    digest: str
    sales: Mapping[str, Decimal]
    costs: Mapping[str, Decimal]

    def reference(self) -> dict[str, str]:
        return {"version": self.version, "sha256": self.digest}


def _unique(pairs: list) -> dict:
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("Duplicate key")
        record[key] = value
    return record


def _rates(record: dict) -> Mapping[str, Decimal]:
    if set(record) != {"currency", "hourly"} or record["currency"] != "NOK":
        raise ValueError("Non-NOK or invalid rate set")
    raw = record["hourly"]
    if not isinstance(raw, dict) or set(raw) != _ROLES:
        raise ValueError("Rates must cover the exact roles")
    result = {}
    for role, amount in raw.items():
        if not isinstance(amount, str) or not _AMOUNT.fullmatch(amount) or Decimal(amount) <= 0:
            raise ValueError("Invalid hourly rate")
        result[role] = Decimal(amount)
    return MappingProxyType(result)


def _load(version: str) -> CompanyBasis:
    directory = setting("COMPANY_NOK_BASIS_DIRECTORY")
    try:
        if not directory or not Path(directory).is_absolute() or not isinstance(version, str) or not _VERSION.fullmatch(version):
            raise ValueError("Invalid basis location")
        with (Path(directory) / f"{version}.json").open("rb") as file:
            raw = file.read(16385)
        if len(raw) > 16384:
            raise ValueError("Oversized basis")
        data = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(data, dict) or set(data) != {"version", "approval", "sales", "costs"} or data["version"] != version or data["approval"] != "owner_approved":
            raise ValueError("Not an approved version")
        return CompanyBasis(version, sha256(raw).hexdigest(), _rates(data["sales"]), _rates(data["costs"]))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
        raise CompanyPricingUnavailable(
            "The company NOK pricing basis is unavailable or incomplete. Review the approved sales and NOK cost configuration."
        ) from None


def active_reference(market: str) -> dict[str, str] | None:
    """Only newly created NO-UK lineages may take the configured company default."""
    if market != "NO-UK":
        return None
    version = setting("COMPANY_NOK_ACTIVE_VERSION")
    if not version:
        return None
    return _load(version).reference()


def resolve_reference(reference: dict[str, str] | None) -> CompanyBasis | None:
    if reference is None:
        return None
    if not isinstance(reference, dict) or set(reference) != {"version", "sha256"}:
        raise CompanyPricingUnavailable("The saved pricing basis reference is invalid.")
    result = _load(reference["version"])
    if result.digest != reference["sha256"]:
        raise CompanyPricingUnavailable("The saved NOK pricing version changed. Restore that version before retrying.")
    return result

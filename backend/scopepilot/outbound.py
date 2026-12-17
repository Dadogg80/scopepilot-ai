"""Outbound email transport for explicit draft sends. Off by default.

Nothing is sent unless OUTBOUND_SEND_ENABLED=true is set and the caller passes an explicit
send through drafts.send. The transport sends a draft version once, using the version id as the
idempotency key, so a retry after a crash cannot deliver the same version twice.
"""

from __future__ import annotations

import json
import os
from urllib.request import Request, urlopen

RESEND_URL = "https://api.resend.com/emails"


class OutboundDisabled(Exception):
    """Sending is switched off for this environment."""


class OutboundRejected(Exception):
    """The provider did not accept the message."""


def enabled(environ=os.environ) -> bool:
    return environ.get("OUTBOUND_SEND_ENABLED", "").strip().lower() == "true"


class ResendTransport:
    def __init__(self, api_key: str, sender: str, environ=os.environ) -> None:
        self._api_key = api_key
        self._sender = sender
        self._environ = environ

    def __call__(self, version_id: str, message: dict) -> None:
        if not enabled(self._environ):
            raise OutboundDisabled("Outbound sending is disabled")
        body = json.dumps({"from": self._sender, "to": [message["to"]],
                           "subject": message["subject"], "text": message["text"]}).encode("utf-8")
        request = Request(RESEND_URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Idempotency-Key": version_id,
        })
        with urlopen(request, timeout=20) as response:
            if response.status not in (200, 201):
                raise OutboundRejected("The provider did not accept the message")


def send_draft(root, run_id: str, kind: str, version: int, to: str, subject: str,
               environ=os.environ) -> dict:
    """Send one stored draft version through Resend, exactly once. Refuses unless enabled and configured."""
    from . import drafts

    if not enabled(environ):
        raise OutboundDisabled("Outbound sending is disabled")
    api_key = environ.get("RESEND_API_KEY", "").strip()
    sender = environ.get("OUTBOUND_SENDER", "").strip()
    if not api_key or not sender:
        raise OutboundDisabled("Outbound sending is not configured")
    transport = ResendTransport(api_key, sender, environ=environ)
    version_id = f"{run_id}:{kind}:{version}"

    def deliver(body: str) -> None:
        transport(version_id, {"to": to, "subject": subject, "text": body})

    return drafts.send(root, run_id, kind, version, deliver)

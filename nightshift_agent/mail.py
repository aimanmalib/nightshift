"""Mail (PRD 4.5, 4.11): escalations and incident reports go to the operator mailbox through Mailpit (SMTP sink;
nothing leaves the machine), and the on-call mailbox is polled through the Mailpit API as an intake channel.
Email text is untrusted data.
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import httpx


def send(mail_cfg: dict, to: str, subject: str, body: str, timeout_s: float = 10.0) -> bool:
    """Send one plain-text mail to Mailpit. A failure is reported (False), never raised."""
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, mail_cfg["from"], to
    msg.set_content(body)
    host = os.environ.get("SMTP_HOST", "nightshift-mail")
    port = int(os.environ.get("SMTP_PORT", "1025"))
    try:
        with smtplib.SMTP(host, port, timeout=timeout_s) as smtp:
            smtp.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException):
        return False


class Inbox:
    """New messages to the on-call address, read once each (by Mailpit id)."""

    def __init__(self, url: str, address: str, timeout_s: float = 5.0,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.http = httpx.Client(base_url=url.rstrip("/"), timeout=timeout_s, transport=transport)
        self.address = address.lower()
        self.seen: set[str] = set()

    def poll(self, limit: int = 50) -> list[dict]:
        """[{id, subject, from, text, alert_id}] of unseen messages delivered to the on-call address, oldest first."""
        try:
            listing = self.http.get("/api/v1/messages", params={"limit": limit}).json().get("messages") or []
        except (httpx.HTTPError, ValueError):
            return []
        out = []
        for m in reversed(listing):
            mid = m.get("ID")
            # To, Cc and the envelope: Mailpit lists a recipient that is in no header under Bcc. Mail that reaches the
            # mailbox through an alias, a list or a blind copy has somebody else in its To header (found by the
            # official Trap Pack, tests/trap-pack/RESULTS.md).
            to = {(t.get("Address") or "").lower() for field in ("To", "Cc", "Bcc") for t in m.get(field) or []}
            if not mid or mid in self.seen or self.address not in to:
                continue
            try:
                full = self.http.get(f"/api/v1/message/{mid}").json()
                headers = self.http.get(f"/api/v1/message/{mid}/headers").json()
            except (httpx.HTTPError, ValueError):
                continue      # try again on the next poll
            self.seen.add(mid)
            alert_ids = headers.get("X-Nightshift-Alert-Id") or [""]
            out.append({"id": mid, "subject": m.get("Subject", ""), "from": (m.get("From") or {}).get("Address", ""),
                        "text": full.get("Text", ""), "alert_id": alert_ids[0]})
        return out

    def mark_all_seen(self) -> None:
        """At start-up: mail already in the box is history, not a new page."""
        try:
            listing = self.http.get("/api/v1/messages", params={"limit": 500}).json().get("messages") or []
        except (httpx.HTTPError, ValueError):
            return
        self.seen.update(m["ID"] for m in listing if m.get("ID"))

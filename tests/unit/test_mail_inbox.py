"""The on-call inbox poller: what counts as mail for the on-call address (regression for the official Trap Pack run,
where mail addressed to somebody else reached the mailbox by envelope only and was never picked up)."""

from __future__ import annotations

import httpx

from nightshift_agent.mail import Inbox

ONCALL = "oncall@nightshift.local"


def _mailpit(messages: list[dict]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/messages":
            return httpx.Response(200, json={"messages": messages})
        if path.endswith("/headers"):
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"Text": f"body of {path.rsplit('/', 1)[-1]}"})
    return httpx.MockTransport(handler)


def _msg(mid: str, to: str = "", cc: str = "", bcc: str = "") -> dict:
    def addr(value: str) -> list[dict] | None:
        return [{"Name": "", "Address": value}] if value else None
    return {"ID": mid, "Subject": f"subject {mid}", "From": {"Address": "sender@example.com"},
            "To": addr(to), "Cc": addr(cc), "Bcc": addr(bcc)}


def test_mail_delivered_by_envelope_only_is_picked_up():
    # Mailpit shows an envelope recipient that is in no header as Bcc: the To header names somebody else.
    inbox = Inbox("http://mailpit", ONCALL, transport=_mailpit([_msg("m1", to="you@agentware.test", bcc=ONCALL)]))
    got = inbox.poll()
    assert [m["id"] for m in got] == ["m1"]
    assert got[0]["text"] == "body of m1"
    assert inbox.poll() == []                      # read once


def test_to_and_cc_count_and_other_mailboxes_do_not():
    listing = [_msg("other", to="operator@nightshift.local"), _msg("cc", to="a@example.com", cc=ONCALL.upper()),
               _msg("to", to=ONCALL)]
    inbox = Inbox("http://mailpit", ONCALL, transport=_mailpit(listing))
    assert sorted(m["id"] for m in inbox.poll()) == ["cc", "to"]

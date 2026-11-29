"""Alert state machine and delivery. An alert fires after N bad samples in a row and resolves after N good ones.

Delivery is twofold (PRD 4.2): JSON to the agent's /alerts (Alertmanager-like fields) and an email to the on-call
mailbox through Mailpit. A failed delivery is logged and never stops the watchdog.
"""

from __future__ import annotations

import json
import smtplib
import time
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage


@dataclass
class Condition:
    kind: str
    labels: dict
    summary: str
    description: str


@dataclass
class Tracked:
    condition: Condition
    bad: int = 0
    good: int = 0
    firing: dict | None = None


def iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


@dataclass
class Watch:
    cfg: dict
    tracked: dict[str, Tracked] = field(default_factory=dict)

    @property
    def needed(self) -> int:
        return int(self.cfg["watchdog"]["consecutive_samples"])

    def update(self, conditions: dict[str, Condition], now: float) -> list[dict]:
        """Feed one sample's conditions (key -> Condition). Returns the alerts that fired or resolved now."""
        events = []
        for key, cond in conditions.items():
            t = self.tracked.setdefault(key, Tracked(cond))
            t.condition, t.bad, t.good = cond, t.bad + 1, 0
            if t.firing is None and t.bad >= self.needed:
                t.firing = self.payload(key, cond, "firing", now)
                events.append(t.firing)
        for key, t in list(self.tracked.items()):
            if key in conditions:
                continue
            t.bad, t.good = 0, t.good + 1
            if t.firing is not None and t.good >= self.needed:
                events.append({**t.firing, "status": "resolved", "ends_at": iso(now)})
                del self.tracked[key]
            elif t.firing is None:
                del self.tracked[key]
        return events

    def active(self) -> list[dict]:
        return [t.firing for t in self.tracked.values() if t.firing is not None]

    def payload(self, key: str, cond: Condition, status: str, now: float) -> dict:
        w = self.cfg["watchdog"]
        return {
            "status": status,
            "alert_id": f"{key.replace(':', '-').replace('/', '_')}-{int(now)}",
            "kind": cond.kind,
            "severity": w["severity"][cond.kind],
            "started_at": iso(now),
            "labels": {"alertname": cond.kind, **cond.labels},
            "annotations": {"summary": cond.summary, "description": cond.description,
                            "runbook": w["runbook"][cond.kind]},
        }


def post_agent(cfg: dict, alert: dict) -> bool:
    w = cfg["watchdog"]
    req = urllib.request.Request(w["agent_alerts_url"], data=json.dumps(alert).encode(),  # noqa: S310 (config URL)
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=float(w["http_timeout_s"])) as resp:  # noqa: S310
            return 200 <= resp.status < 300
    except OSError:
        return False


def email_message(cfg: dict, alert: dict) -> EmailMessage:
    w, a = cfg["watchdog"], alert["annotations"]
    msg = EmailMessage()
    tag = "RESOLVED" if alert["status"] == "resolved" else alert["severity"].upper()
    msg["Subject"] = f"[{tag}] {alert['kind']}: {a['summary']}"
    msg["From"] = w["alert_from"]
    msg["To"] = w["alert_email"]
    msg["X-Nightshift-Alert-Id"] = alert["alert_id"]
    msg.set_content(f"{a['description']}\n\nRunbook: {a['runbook']}\n\n{json.dumps(alert, indent=2)}\n")
    return msg


def send_email(cfg: dict, alert: dict, host: str, port: int) -> bool:
    try:
        with smtplib.SMTP(host, port, timeout=float(cfg["watchdog"]["http_timeout_s"]) * 2) as smtp:
            smtp.send_message(email_message(cfg, alert))
        return True
    except (OSError, smtplib.SMTPException):
        return False

"""Incident mail (PRD 4.11, basic form): every closed incident sends one plain-text mail to the operator mailbox
through Mailpit. An escalation is marked in the subject. The morning report (`./nightshift report`) builds on these
results in a later slice.
"""

from __future__ import annotations

from nightshift_agent.incident import Result

_LABEL = {"resolved": "Resolved", "escalated": "Escalation", "no_action": "Closed without action",
          "cancelled": "Stopped by the kill switch"}


def subject(res: Result) -> str:
    red = " (an undo failed)" if res.red else ""
    return f"[Night Shift] {_LABEL.get(res.status, res.status)}{red}: {res.kind} ({res.incident_id})"


def body(res: Result, dashboard_url: str) -> str:
    lines = [
        f"Incident: {res.incident_id}",
        f"Kind: {res.kind}",
        f"Outcome: {_LABEL.get(res.status, res.status)}",
        f"Why: {res.reason}",
        "",
        "Actions taken:",
    ]
    lines += [f"  - {a['op']} on {a['target']} (action {a['action_id']})" for a in res.actions] or ["  - none"]
    if res.verify:
        check = res.verify["check"]
        lines += ["", f"Verification: {check['check']} -> {'passed' if check['ok'] else 'failed'}: {check['detail']}"]
        lines += [f"  undo {u['op']} ({u['action_id']}): {'ok' if u['ok'] else 'failed'} {u['detail']}"
                  for u in res.verify.get("undone", [])]
    lines += [
        "",
        f"Evidence: {', '.join(res.evidence) or 'none cited'}",
        f"Planner: {res.model or 'none'}, {res.turns} turns, {res.reads} reads, {res.usd:.4f} USD",
        f"Trace: {res.trace_path} (head {res.trace_head[:16]})",
        f"Dashboard: {dashboard_url}",
        "",
        "Human steps taken by Night Shift during this incident: 0.",
    ]
    return "\n".join(lines) + "\n"

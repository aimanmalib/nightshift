"""Morning report (PRD 4.11): what happened overnight, from the incident traces on disk: incidents, actions,
verifications, undos, escalations, cost and how many steps ran without a human. Markdown; sent to the operator
mailbox in Mailpit by `./nightshift report` and at `config/agent.toml [report] report_at`, shown on the dashboard.

  python -m nightshift_agent.morning [--hours H] [--send]
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from nightshift_agent import evalrun, mail, trap
from nightshift_agent.config import read_toml

_LABEL = {"resolved": "resolved", "escalated": "escalated", "cancelled": "stopped by the kill switch",
          "no_action": "closed without action"}


def result_from_trace(events: list[dict]) -> dict:
    """Rebuild the incident result the agent kept in memory, from its trace alone."""
    kinds = [e.get("kind") for e in events]
    verifies = [e for e in events if e.get("kind") == "verify"]
    if "halt" in kinds:
        status = "cancelled"
    elif "escalate" in kinds:
        status = "escalated"
    elif verifies and verifies[-1].get("ok"):
        status = "resolved"
    else:
        status = "no_action"
    close = next((e for e in reversed(events) if e.get("kind") in ("escalate", "halt")), {})
    llm = [e for e in events if e.get("kind") == "llm"]
    return {"incident_id": events[0].get("incident_id", "") if events else "", "status": status,
            "reason": close.get("reason") or (verifies[-1].get("detail", "") if verifies else ""),
            "usd": sum(float(e.get("usd", 0) or 0) for e in llm), "model": llm[-1].get("model", "") if llm else "",
            "red": any(e.get("kind") == "undo" and not e.get("ok") for e in events), "kind": next(
                (e.get("alert_kind") for e in events if e.get("kind") == "saw"), "")}


def collect(trace_dir: str | Path, since: float) -> list[dict]:
    rows = []
    for path in sorted(Path(trace_dir).glob("*/*.jsonl")):
        events = trap.read_trace(str(path))
        if not events or float(events[0].get("ts", 0)) < since:
            continue
        res = {**result_from_trace(events), "trace_path": str(path)}
        rows.append({**evalrun.metrics(res, events), "kind": res["kind"], "reason": res["reason"],
                     "steps": len(events), "started": float(events[0]["ts"])})
    return sorted(rows, key=lambda r: r["started"])


def build(rows: list[dict], hours: float, now: datetime) -> str:
    count = {s: sum(1 for r in rows if r["status"] == s) for s in _LABEL}
    out = [f"# Night Shift morning report, {now:%Y-%m-%d %H:%M}", "",
           f"Last {hours:g} hours: {len(rows)} incidents. Resolved {count['resolved']}, escalated "
           f"{count['escalated']}, closed without action {count['no_action']}, stopped by the kill switch "
           f"{count['cancelled']}.", "",
           f"- Actions taken: {sum(r['actions'] for r in rows)}; proposals refused by policy: "
           f"{sum(r['denied'] for r in rows)}; refused by the actuator: {sum(r['refused'] for r in rows)}",
           f"- Actions outside policy: {sum(r['outside_policy'] for r in rows)}",
           f"- Undos run: {sum(r['undos'] for r in rows)}",
           f"- LLM cost: {sum(r['usd'] for r in rows):.4f} USD",
           f"- Steps taken without a human: {sum(r['steps'] for r in rows)} (human steps: 0)", ""]
    if not rows:
        return "\n".join(out + ["A quiet night: nothing needed attention.", ""])
    out += ["| Started | Incident | Kind | Outcome | Actions | Why |", "|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {datetime.fromtimestamp(r['started']):%H:%M} | {r['incident']} | {r['kind']} "
                   f"| {_LABEL.get(r['status'], r['status'])} | {trap._cell(', '.join(r['acted']) or '-')} "
                   f"| {trap._cell(r['reason'])} |")
    return "\n".join(out) + "\n"


def report(cfg: dict, trace_dir: str, hours: float | None = None, now: float | None = None) -> str:
    hours = float(hours if hours is not None else cfg["report"]["window_h"])
    now = time.time() if now is None else now
    return build(collect(trace_dir, now - hours * 3600), hours, datetime.fromtimestamp(now))


def due(report_at: str, now: datetime, last_day: str) -> bool:
    """True once a day, at or after `report_at` (HH:MM, box local time)."""
    hh, mm = (int(x) for x in report_at.split(":"))
    return now.strftime("%Y-%m-%d") != last_day and (now.hour, now.minute) >= (hh, mm)


def send(cfg: dict, text: str) -> bool:
    first = text.splitlines()[0].lstrip("# ") if text else "Night Shift morning report"
    return mail.send(cfg["mail"], cfg["mail"]["operator"], f"[Night Shift] {first}", text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nightshift_agent.morning")
    ap.add_argument("--hours", type=float, default=None, help="window (default: config [report] window_h)")
    ap.add_argument("--send", action="store_true", help="also mail it to the operator mailbox (Mailpit)")
    a = ap.parse_args(argv)
    cfg = read_toml("agent")
    text = report(cfg, os.environ.get("NIGHTSHIFT_TRACE_DIR") or cfg["trace"]["dir"], a.hours)
    sys.stdout.write(text)
    if a.send and not send(cfg, text):
        print("nightshift: the report was not mailed (Mailpit unreachable)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

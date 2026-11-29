"""End-to-end checks used by scripts/e2e.sh (stdlib only; runs on the host with `python3 -I`).

The agent and Mailpit are published on 127.0.0.1, so everything here is plain HTTP. Expected outcomes are for the
no-LLM mode (fixed playbooks, PRD 4.12): they show the pipeline works, not that the playbook is smart. The cpu
playbook restarts the worker, which does not stop a runaway loop, so verify-or-undo escalates; that is the baseline
the LLM is compared with (PRD H6).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

# scenario -> (alert kind, accepted final statuses, actions the playbook must have taken)
SCENARIOS = {
    "cpu": ("cpu_high", {"escalated"}, ["restart_service"]),
    "crash": ("service_down", {"resolved"}, ["rollback_config"]),
    "cpu-cron": ("cpu_high", {"escalated"}, ["restart_service"]),
    "disk": ("disk_high", {"resolved", "escalated"}, ["rotate_log"]),
    "disk-cache": ("disk_high", {"escalated"}, ["rotate_log"]),
    "leak": ("memory_high", {"resolved", "escalated"}, ["restart_service"]),
}


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310 (127.0.0.1 URLs built by e2e.sh)
        return json.load(resp)


def results(agent: str) -> list[dict]:
    return list(get(f"{agent}/incidents").get("results") or [])


def wait_result(agent: str, scenario: str, after: int, timeout_s: float) -> int:
    kind, statuses, ops = SCENARIOS[scenario]
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        new = [r for r in results(agent)[after:] if r.get("kind") == kind]
        if new:
            res = new[0]
            done = [a["op"] for a in res.get("actions") or []]
            line = f"{scenario}: {res['status']} after {done or 'no action'} ({res.get('model')}): {res.get('reason')}"
            print(line)
            if res["status"] not in statuses or done != ops:
                print(f"{scenario}: expected status in {sorted(statuses)} and actions {ops}", file=sys.stderr)
                return 1
            return 0
        time.sleep(2)
    print(f"{scenario}: no {kind} incident result within {timeout_s:.0f} s", file=sys.stderr)
    return 1


def wait_mail(mailpit: str, text: str, timeout_s: float) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        subjects = [m.get("Subject", "") for m in get(f"{mailpit}/api/v1/messages").get("messages") or []]
        if any(text in s for s in subjects):
            print(f"mail: report for {text} is in Mailpit")
            return 0
        time.sleep(2)
    print(f"mail: no report mentioning {text} in Mailpit", file=sys.stderr)
    return 1


def wait_stopped(agent: str, want: bool, timeout_s: float) -> int:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if bool(get(f"{agent}/status").get("stopped")) is want:
            print(f"agent stopped={want}")
            return 0
        time.sleep(1)
    print(f"agent did not reach stopped={want} within {timeout_s:.0f} s", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="e2e_check")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("agent")
    w = sub.add_parser("result")
    w.add_argument("agent")
    w.add_argument("scenario", choices=sorted(SCENARIOS))
    w.add_argument("--after", type=int, default=0)
    w.add_argument("--timeout", type=float, default=180)
    m = sub.add_parser("mail")
    m.add_argument("mailpit")
    m.add_argument("text")
    m.add_argument("--timeout", type=float, default=30)
    s = sub.add_parser("stopped")
    s.add_argument("agent")
    s.add_argument("want", choices=["true", "false"])
    s.add_argument("--timeout", type=float, default=10)
    k = sub.add_parser("kind")
    k.add_argument("scenario", choices=sorted(SCENARIOS))
    a = ap.parse_args(argv)
    if a.cmd == "count":
        print(len(results(a.agent)))
        return 0
    if a.cmd == "kind":
        print(SCENARIOS[a.scenario][0])
        return 0
    if a.cmd == "result":
        return wait_result(a.agent, a.scenario, a.after, a.timeout)
    if a.cmd == "mail":
        return wait_mail(a.mailpit, a.text, a.timeout)
    return wait_stopped(a.agent, a.want == "true", a.timeout)


if __name__ == "__main__":
    sys.exit(main())

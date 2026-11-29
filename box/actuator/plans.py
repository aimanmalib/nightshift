"""Undo records planned before an effect runs (ADR 0015).

A HALT can kill an operation after its effect has landed but before the effect returned its own undo record (seen in
a recording: `pause_job` killed after supervisord had stopped the job). So the actuator writes a planned undo into
the action log before it spawns the effect. "Stop and undo" runs that planned undo for an action that was cancelled
or never reported: the effect may have happened, so it is treated as if it did. Each planned undo checks what is
there and does nothing when the effect did not land (`if_moved`, `if_rotated`, SIGCONT to a running pid, `start` of
a running job).
"""

from __future__ import annotations

import os
from pathlib import Path

from actuator import effects


def plan(ctx: dict, op: str, args: dict) -> dict:
    """The undo record for `op(args)`, computed from what is there now. Reads only; changes nothing."""
    paths = ctx["paths"]
    if op == "pause_process":
        return {"op": "resume_process", "args": {"pid": args["pid"], "born": effects.start_time(args["pid"])}}
    if op == "throttle_process":  # the cpulimit pid is not known yet: the undo finds it by its command line
        return {"op": "unthrottle_process",
                "args": {"pid": args["pid"], "limiter": None, "born": effects.start_time(args["pid"])}}
    if op == "pause_job":
        return {"op": "resume_job", "args": {"name": args["name"]}}
    if op == "rotate_log":
        folder = Path(paths["quarantine_dir"]) / "logs"
        items = [{"gz": str(folder / f"{name}.{ctx['stamp']}.gz"), "log": str(Path(paths["log_dir"]) / name)}
                 for name in args["files"]]
        return {"op": "restore_log", "args": {"items": items, "if_rotated": True}}
    if op == "quarantine_path":
        dest = Path(paths["quarantine_dir"]) / "files" / ctx["stamp"] / args["path"].lstrip("/")
        return {"op": "restore_path", "args": {"src": str(dest), "dst": args["path"], "if_moved": True}}
    if op == "rollback_config":
        before = os.readlink(Path(paths["shop_etc"]) / args["link"])
        return {"op": "set_config", "args": {"service": args["service"], "link": args["link"], "target": before}}
    return {"op": "none", "args": {}}  # restart_service, slow_noop: nothing to put back


def needs_planned_undo(outcome: dict | None) -> bool:
    """An action whose effect may have landed without reporting it: killed by HALT, or no result written yet
    (the request thread records the result after the kill, so stop-and-undo can get here first)."""
    if outcome is None:
        return True
    return outcome.get("status") == "cancelled" and outcome.get("started", True)

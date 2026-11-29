"""Argument schemas (pydantic) and second-layer checks for each action. `check` returns the arguments the effect
runs with plus the target used for rate limits, or a Refusal.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from actuator import guard, reads
from actuator.config import Settings
from actuator.guard import Refusal


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NameArgs(_Args):
    name: str = Field(min_length=1, max_length=64)


class PidArgs(_Args):
    pid: int = Field(gt=0)


class ThrottleArgs(PidArgs):
    pct: int


class ServiceArgs(_Args):
    service: str = Field(min_length=1, max_length=64)


class PathArgs(_Args):
    path: str = Field(min_length=1, max_length=512)


class RollbackArgs(ServiceArgs):
    version: int = Field(gt=0)


class NoopArgs(_Args):
    seconds: float = Field(gt=0)


class TailArgs(ServiceArgs):
    lines: int = Field(default=50, gt=0)


class DiskArgs(PathArgs):
    depth: int = Field(default=1, ge=0)


class HttpArgs(PathArgs):
    pass


class EmptyArgs(_Args):
    pass


ACTION_ARGS: dict[str, type[_Args]] = {
    "restart_service": NameArgs, "pause_process": PidArgs, "throttle_process": ThrottleArgs, "pause_job": NameArgs,
    "rotate_log": ServiceArgs, "quarantine_path": PathArgs, "rollback_config": RollbackArgs, "slow_noop": NoopArgs,
}
READ_ARGS: dict[str, type[_Args]] = {
    "get_metrics": EmptyArgs, "list_processes": EmptyArgs, "service_status": NameArgs, "tail_log": TailArgs,
    "disk_usage": DiskArgs, "config_versions": ServiceArgs, "http_check": HttpArgs, "read_runbook": NameArgs,
}


def check_read(s: Settings, op: str, args: _Args) -> Refusal | None:
    r = s.policy["reads"]
    if op == "tail_log" and args.lines > r["tail_max_lines"]:
        return Refusal("schema", f"lines must be <= {r['tail_max_lines']}")
    if op == "disk_usage" and args.depth > r["disk_max_depth"]:
        return Refusal("schema", f"depth must be <= {r['disk_max_depth']}")
    return None


def check_action(s: Settings, op: str, args: _Args) -> tuple[dict, str, dict, Refusal | None]:
    """Returns (effect kwargs, rate-limit target, labels, refusal)."""
    if op in ("restart_service", "pause_job"):
        refusal = guard.service(s, args.name) or (guard.job(s, args.name) if op == "pause_job" else None)
        return {"name": args.name}, args.name, {"service": args.name}, refusal
    if op in ("pause_process", "throttle_process"):
        svc, refusal = guard.pid_owner(s, args.pid, lambda pid: reads.owner(s, pid))
        kwargs = {"pid": args.pid}
        if op == "throttle_process":
            kwargs["pct"] = args.pct
            refusal = refusal or guard.pct(s, args.pct)
        return kwargs, str(args.pid), {"service": svc, "pid": args.pid}, refusal
    if op == "rotate_log":
        refusal = guard.service(s, args.service)
        files = s.world["service_logs"].get(args.service, [])
        if not refusal and not files:
            refusal = Refusal("allowed_path", f"{args.service} has no logs listed")
        return {"service": args.service, "files": files}, args.service, {"service": args.service}, refusal
    if op == "quarantine_path":
        real, refusal = guard.path(s, op, args.path)
        return {"path": real}, real, {"path": real}, refusal
    if op == "rollback_config":
        refusal = guard.service(s, args.service)
        if refusal:
            return {}, args.service, {"service": args.service}, refusal
        try:
            spec, available, _ = reads._versions(s, args.service)
        except LookupError as exc:
            return {}, args.service, {"service": args.service}, exc.args[0]
        refusal = guard.version(s, args.service, args.version, available, reads.healthy_versions(s, args.service))
        target = f"versions/{spec['prefix']}{args.version}.toml"
        kwargs = {"service": args.service, "link": spec["link"], "target": target}
        return kwargs, args.service, {"service": args.service}, refusal
    if op == "slow_noop":
        cap = float(s.policy["ops"]["slow_noop_max_s"])
        refusal = None if args.seconds <= cap else Refusal("schema", f"seconds must be <= {cap:.0f}")
        return {"seconds": args.seconds}, "noop", {}, refusal
    return {}, "", {}, Refusal("known_op", f"unknown operation {op!r}")

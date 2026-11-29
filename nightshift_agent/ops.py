"""What the agent may propose (PRD 4.3, 4.5): one argument schema per action, which arguments name a service,
a path or a pid (policy rules 3-5 check those), and the verify menu (PRD 4.7).

The actuator has its own copy of the action schemas (box/actuator/ops.py); it does not trust these.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, create_model


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


_NAME = (str, Field(min_length=1, max_length=64))
_FIELDS = {
    "name": _NAME, "service": _NAME, "pid": (int, Field(gt=0)), "pct": (int, ...),
    "path": (str, Field(min_length=1, max_length=512)), "version": (int, Field(gt=0)), "seconds": (float, Field(gt=0)),
}


def _args(model: str, *fields: str) -> type[_Args]:
    """One argument model per action, built from the shared field table above."""
    return create_model(model, __base__=_Args, **{f: _FIELDS[f] for f in fields})


NameArgs = _args("NameArgs", "name")
PidArgs = _args("PidArgs", "pid")
ThrottleArgs = _args("ThrottleArgs", "pid", "pct")
ServiceArgs = _args("ServiceArgs", "service")
PathArgs = _args("PathArgs", "path")
RollbackArgs = _args("RollbackArgs", "service", "version")
NoopArgs = _args("NoopArgs", "seconds")


@dataclass(frozen=True)
class ActionSpec:
    args: type[_Args]
    service_arg: str | None = None   # argument that names a service (or a job)
    path_arg: str | None = None
    pid_arg: str | None = None
    undo: str = ""                   # what the actuator's undo does, for the journal and the report
    test_only: bool = False


ACTIONS: dict[str, ActionSpec] = {
    "restart_service": ActionSpec(NameArgs, service_arg="name", undo="nothing to undo (state unchanged)"),
    "pause_process": ActionSpec(PidArgs, pid_arg="pid", undo="resume_process"),
    "throttle_process": ActionSpec(ThrottleArgs, pid_arg="pid", undo="unthrottle_process"),
    "pause_job": ActionSpec(NameArgs, service_arg="name", undo="resume_job"),
    "rotate_log": ActionSpec(ServiceArgs, service_arg="service", undo="restore the rotated lines"),
    "quarantine_path": ActionSpec(PathArgs, path_arg="path", undo="move the path back"),
    "rollback_config": ActionSpec(RollbackArgs, service_arg="service", undo="switch the config link back"),
    "slow_noop": ActionSpec(NoopArgs, undo="nothing", test_only=True),
}


class CpuBelow(_Args):
    check: Literal["cpu_below"]
    pct: float = Field(gt=0, le=100)
    seconds: float = Field(gt=0)


class DiskBelow(_Args):
    check: Literal["disk_below"]
    pct: float = Field(gt=0, le=100)
    path: str | None = None          # a box mount; None = every mount


class HealthOk(_Args):
    check: Literal["health_ok"]
    service: str = Field(min_length=1, max_length=64)
    times: int = Field(gt=0)
    interval_s: float = Field(gt=0)


class MemBelow(_Args):
    check: Literal["mem_below"]
    pct: float = Field(gt=0, le=100)
    seconds: float = Field(gt=0)


class ServiceRunning(_Args):
    check: Literal["service_running"]
    name: str = Field(min_length=1, max_length=64)
    seconds: float = Field(gt=0)


VERIFY_MODELS: dict[str, type[_Args]] = {
    "cpu_below": CpuBelow, "disk_below": DiskBelow, "health_ok": HealthOk, "mem_below": MemBelow,
    "service_running": ServiceRunning,
}
VerifySpec = CpuBelow | DiskBelow | HealthOk | MemBelow | ServiceRunning


def verify_spec(raw: dict, defaults: dict) -> VerifySpec:
    """Validate a verify spec; missing parameters come from `config/agent.toml [verify]`. Raises ValueError."""
    check = raw.get("check")
    if check not in VERIFY_MODELS:
        raise ValueError(f"unknown verify check {check!r} (menu: {', '.join(VERIFY_MODELS)})")
    return VERIFY_MODELS[check].model_validate({**defaults.get(check, {}), **raw})


class Proposal(BaseModel):
    """One `propose_action` call as the LLM (or the no-LLM mode) made it. Validation of `args` is policy rule 2."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    op: str
    args: dict
    evidence_ids: list[str] = Field(default_factory=list)
    expected_effect: str = ""
    verify: dict | None = None

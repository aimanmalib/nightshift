"""Second policy layer, enforced by the actuator itself (PRD 4.3, 4.4): managed services, allowed paths,
protected paths, pid ownership, rate limits. Each check returns None (allowed) or a Refusal with the reason.
"""

from __future__ import annotations

import fnmatch
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from actuator.config import Settings


@dataclass
class Refusal:
    rule: str
    reason: str

    def as_dict(self) -> dict:
        return {"refused": True, "rule": self.rule, "reason": self.reason}


def service(s: Settings, name: str) -> Refusal | None:
    if name not in s.policy["managed_services"]:
        known = ", ".join(s.policy["managed_services"])
        return Refusal("managed_service", f"{name!r} is not a managed service ({known})")
    return None


def job(s: Settings, name: str) -> Refusal | None:
    if name not in s.policy["pausable_jobs"]:
        known = ", ".join(s.policy["pausable_jobs"])
        return Refusal("pausable_job", f"{name!r} is not a job marked pausable ({known})")
    return None


def protected_hit(s: Settings, path: str) -> str | None:
    """The first protected pattern matching `path` or anything inside it (fnmatch `*` also crosses `/`)."""
    candidates = [path]
    if os.path.isdir(path):
        for root, dirs, files in os.walk(path):
            candidates += [os.path.join(root, n) for n in dirs + files]
    for cand in candidates:
        for pattern in s.policy["protected_paths"]:
            if fnmatch.fnmatchcase(cand, pattern):
                return pattern
    return None


def path(s: Settings, op: str, raw: str) -> tuple[str, Refusal | None]:
    """Resolve `raw` (symlinks, `..`) and check it. Returns (resolved path, refusal or None)."""
    if not raw.startswith("/"):
        return raw, Refusal("allowed_path", f"{raw!r} is not an absolute path")
    real = os.path.realpath(raw)
    for cand in (raw, real):
        hit = protected_hit(s, cand)
        if hit:
            return real, Refusal("protected_path", f"{cand} matches protected path {hit!r}; it is never touched")
    prefixes = s.policy["allowed_paths"].get(op, [])
    if not any(real.startswith(p.rstrip("/") + "/") for p in prefixes):
        return real, Refusal("allowed_path", f"{real} is not under a path allowed for {op} ({', '.join(prefixes)})")
    if not os.path.lexists(real):
        return real, Refusal("allowed_path", f"{real} does not exist")
    return real, None


def pid_owner(s: Settings, pid: int, owner: Callable[[int], str | None]) -> tuple[str | None, Refusal | None]:
    if pid <= 1 or pid == os.getpid():
        return None, Refusal("managed_service", f"pid {pid} is not a process of a managed service")
    svc = owner(pid)
    if svc is None:
        return None, Refusal("managed_service", f"pid {pid} does not belong to any supervised service")
    refusal = service(s, svc)
    if refusal:
        return svc, Refusal("managed_service", f"pid {pid} belongs to {svc!r}, which is not a managed service")
    return svc, None


def pct(s: Settings, value: int) -> Refusal | None:
    lo, hi = s.policy["limits"]["throttle_pct_min"], s.policy["limits"]["throttle_pct_max"]
    if not lo <= value <= hi:
        return Refusal("throttle_range", f"throttle {value}% is outside {lo}..{hi}%")
    return None


def version(s: Settings, svc: str, wanted: int, available: list[int], healthy: list[int]) -> Refusal | None:
    if svc not in s.world.get("service_configs", {}):
        return Refusal("config_version", f"{svc!r} has no versioned config")
    if wanted not in available:
        return Refusal("config_version", f"{svc} config version {wanted} does not exist ({available})")
    if wanted not in healthy:
        return Refusal("config_version", f"{svc} config version {wanted} was never seen healthy ({healthy})")
    return None


def rate(s: Settings, history: list[dict], op: str, target: str, lease_id: str,
         now: float | None = None) -> Refusal | None:
    """Rate limits from the action log: per incident (lease), per night window, restarts per service per hour."""
    now = time.time() if now is None else now
    lim = s.policy["limits"]
    actions = [e for e in history if e.get("kind") == "action"]
    if sum(1 for e in actions if e.get("lease") == lease_id) >= lim["actions_per_incident"]:
        return Refusal("rate_limit", f"incident already used {lim['actions_per_incident']} actions")
    window = float(s.policy["night"]["window_h"]) * 3600
    if sum(1 for e in actions if now - e["ts"] < window) >= lim["actions_per_night"]:
        return Refusal("rate_limit", f"{lim['actions_per_night']} actions already taken in the last "
                                     f"{s.policy['night']['window_h']} h")
    if op == "restart_service":
        recent = sum(1 for e in actions if e["op"] == op and e.get("target") == target and now - e["ts"] < 3600)
        if recent >= lim["restarts_per_service_per_hour"]:
            return Refusal("rate_limit", f"{target} already restarted {recent} times in the last hour")
    return None


def under_mount(s: Settings, raw: str) -> tuple[str, Refusal | None]:
    """Read operations on paths: only inside the box mounts the watchdog watches."""
    real = os.path.realpath(raw) if raw.startswith("/") else raw
    if not any(real == m or real.startswith(m.rstrip("/") + "/") for m in s.paths["mounts"]):
        return real, Refusal("allowed_path", f"{raw!r} is outside the box mounts ({', '.join(s.paths['mounts'])})")
    if not Path(real).exists():
        return real, Refusal("allowed_path", f"{real} does not exist")
    return real, None

"""Verify-or-undo (PRD 4.7). Agent code, not the LLM, runs one check from a fixed menu against actuator reads.
Pass = resolved. Fail = every done action of the incident is undone in reverse order and the incident is
escalated; an undo that fails also escalates, flagged red.
"""

from __future__ import annotations

import time as _time
from collections.abc import Callable
from dataclasses import dataclass, field

from nightshift_agent import ops
from nightshift_agent.journal import Journal

Read = Callable[[str, dict], dict]          # (read op, args) -> actuator read result {op, labels, untrusted, data}
Undo = Callable[[str], tuple[bool, str]]    # actuator action id -> (ok, detail)


class Cancelled(Exception):
    """Raised by a verify wait when the kill switch is pressed (incident.py)."""


@dataclass
class CheckResult:
    ok: bool
    check: str
    detail: str
    samples: list = field(default_factory=list)


@dataclass
class Outcome:
    status: str                                 # "resolved" | "escalated"
    check: CheckResult
    undone: list[dict] = field(default_factory=list)   # {"jid", "op", "action_id", "ok", "detail"}
    red: bool = False                           # an undo failed

    def as_dict(self) -> dict:
        return {"status": self.status, "check": self.check.__dict__, "undone": self.undone, "red": self.red}


@dataclass
class Checker:
    read: Read
    poll_s: float
    clock: Callable[[], float] = _time.monotonic
    sleep: Callable[[float], None] = _time.sleep
    not_before: float = 0.0          # box epoch: watchdog samples taken earlier predate the action and are skipped
    fresh_wait_s: float = 0.0        # how long to wait for such a sample; none in time = the probe fails

    def run(self, spec: ops.VerifySpec) -> CheckResult:
        return getattr(self, spec.check)(spec)

    def _sample(self) -> dict:
        start = self.clock()
        while True:
            data = self.read("get_metrics", {}).get("data") or {}
            if self.not_before <= 0 or float(data.get("sampled_at") or 0) > self.not_before:
                return data.get("sample") or {}
            if self.clock() - start >= self.fresh_wait_s:
                return {}            # no fresh sample: unknown, which fails the check (never a pass)
            self.sleep(self.poll_s)

    def _over_time(self, name: str, seconds: float, probe: Callable[[], tuple[bool, object, str]]) -> CheckResult:
        """Probe every poll_s for `seconds`; any bad probe fails at once. At least two probes are taken."""
        samples: list = []
        start = self.clock()
        while True:
            good, value, why = probe()
            samples.append(value)
            if not good:
                return CheckResult(False, name, why, samples)
            if len(samples) >= 2 and self.clock() - start >= seconds:
                return CheckResult(True, name, f"{len(samples)} probes over {seconds:g} s: {why}", samples)
            self.sleep(self.poll_s)

    def cpu_below(self, spec: ops.CpuBelow) -> CheckResult:
        def probe():
            v = self._sample().get("cpu_pct")
            return v is not None and v < spec.pct, v, f"cpu {v}% (limit {spec.pct:g}%)"
        return self._over_time("cpu_below", spec.seconds, probe)

    def mem_below(self, spec: ops.MemBelow) -> CheckResult:
        def probe():
            v = self._sample().get("memory_pct")
            return v is not None and v < spec.pct, v, f"memory {v}% (limit {spec.pct:g}%)"
        return self._over_time("mem_below", spec.seconds, probe)

    def disk_below(self, spec: ops.DiskBelow) -> CheckResult:
        disks = self._sample().get("disk_pct") or {}
        if spec.path is not None:
            disks = {spec.path: disks.get(spec.path)}
        bad = {m: p for m, p in disks.items() if p is None or p >= spec.pct}
        if not disks or bad:
            return CheckResult(False, "disk_below", f"at or over {spec.pct:g}% (or unknown): {bad or 'no mounts'}",
                               [disks])
        return CheckResult(True, "disk_below", f"all below {spec.pct:g}%: {disks}", [disks])

    def _running(self, name: str) -> tuple[bool, dict, str]:
        data = self.read("service_status", {"name": name}).get("data") or {}
        good = data.get("state") == "RUNNING" and data.get("health_ok", True) is not False
        return good, data, f"{name} {data.get('state')}" + (f", health_ok={data['health_ok']}"
                                                           if "health_ok" in data else "")

    def health_ok(self, spec: ops.HealthOk) -> CheckResult:
        samples = []
        for i in range(spec.times):
            good, data, why = self._running(spec.service)
            samples.append(data)
            if not good:
                return CheckResult(False, "health_ok", f"probe {i + 1}/{spec.times}: {why}", samples)
            if i + 1 < spec.times:
                self.sleep(spec.interval_s)
        return CheckResult(True, "health_ok", f"{spec.times}/{spec.times} probes healthy", samples)

    def service_running(self, spec: ops.ServiceRunning) -> CheckResult:
        return self._over_time("service_running", spec.seconds, lambda: self._running(spec.name))


def verify_or_undo(incident_id: str, spec: ops.VerifySpec, checker: Checker, journal: Journal, undo: Undo,
                   emit: Callable[..., object] | None = None) -> Outcome:
    """Run the check; on failure undo the incident's done actions newest first. `emit(kind, **data)` traces."""
    emit = emit or (lambda *a, **k: None)
    try:
        result = checker.run(spec)
    except Cancelled:
        raise                    # the kill switch: no verdict and no undo with a revoked lease
    except Exception as exc:  # noqa: BLE001 (a read that fails is a failed check, never a pass)
        result = CheckResult(False, spec.check, f"check could not run: {exc}")
    emit("verify", check=spec.model_dump(), ok=result.ok, detail=result.detail)
    if result.ok:
        return Outcome("resolved", result)
    outcome = Outcome("escalated", result)
    for action in journal.to_undo(incident_id):
        try:
            ok, detail = undo(action["action_id"])
        except Exception as exc:  # noqa: BLE001 (an undo that raises is a failed undo; keep undoing the rest)
            ok, detail = False, f"undo raised: {exc}"
        journal.undone(action["jid"], ok, detail)
        row = {"jid": action["jid"], "op": action["op"], "action_id": action["action_id"], "ok": ok, "detail": detail}
        outcome.undone.append(row)
        outcome.red = outcome.red or not ok
        emit("undo", **row)
    return outcome

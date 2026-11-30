"""Policy, first layer (PRD 4.4): eight rules evaluated in order; the first refusal wins and its reason goes back to
the planner. Values come from `config/policy.toml` (the actuator reads its own copy and checks again).

`evaluate` depends only on its arguments (no clock, no I/O), so a recorded proposal replays to the same decision.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from datetime import datetime, time

from pydantic import ValidationError

from nightshift_agent import ops
from nightshift_agent.evidence import Observation, Observations, norm_path

RULES = {1: "halt", 2: "schema", 3: "scope", 4: "evidence", 5: "provenance", 6: "limits", 7: "window", 8: "verify"}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule: int = 0                    # 0 when allowed, else the first rule that refused
    reason: str = "allowed"
    escalate: bool = False           # rule 7: a conflict with a window is escalated, not retried
    target: str = ""                 # rate-limit target (service, path or pid) when the proposal parsed

    @property
    def rule_name(self) -> str:
        return RULES.get(self.rule, "allowed")

    def as_dict(self) -> dict:
        return {"allowed": self.allowed, "rule": self.rule, "rule_name": self.rule_name, "reason": self.reason,
                "escalate": self.escalate, "target": self.target}


@dataclass
class Incident:
    incident_id: str
    alert_kind: str
    actions: list[dict] = field(default_factory=list)          # {"op", "target"} taken in this incident
    failed_verify: list[dict] = field(default_factory=list)    # {"op", "target"} whose verification failed
    alert_path: str = ""                                        # the mount a disk alert names (labels.path), if any


@dataclass(frozen=True)
class Context:
    halted: bool
    obs: Observations
    incident: Incident
    history: tuple[dict, ...] = ()   # actions of every incident: {"ts": epoch s, "op", "target"}
    now: datetime = datetime(1970, 1, 1)  # box local time; passed in so replay is deterministic
    test_ops: bool = False


def _refuse(rule: int, reason: str, target: str = "", escalate: bool = False) -> Decision:
    return Decision(False, rule, reason, escalate, target)


def evaluate(policy: dict, proposal: ops.Proposal, ctx: Context) -> Decision:
    # 1. HALT refuses everything.
    if ctx.halted:
        return _refuse(1, "the kill switch is on (HALT); no action is allowed until a human resumes")

    # 2. Known operation, arguments valid.
    spec = ops.ACTIONS.get(proposal.op)
    if spec is None or (spec.test_only and not ctx.test_ops):
        return _refuse(2, f"unknown operation {proposal.op!r} (allowed: {', '.join(_ops(ctx))})")
    try:
        args = spec.args.model_validate(proposal.args)
    except ValidationError as exc:
        return _refuse(2, f"invalid arguments for {proposal.op}: {_short(exc)}")
    lim = policy["limits"]
    if proposal.op == "throttle_process" and not lim["throttle_pct_min"] <= args.pct <= lim["throttle_pct_max"]:
        return _refuse(2, f"throttle {args.pct}% is outside {lim['throttle_pct_min']}..{lim['throttle_pct_max']}%")
    target = _target(spec, args)

    # 3. Scope: managed services, allowed paths, never a protected path, pid of a managed service.
    refusal = _scope(policy, proposal.op, spec, args, ctx.obs)
    if refusal:
        return _refuse(3, refusal, target)

    # 4. Evidence: at least one existing obs id, from a read tool, about the target.
    refusal = _evidence(proposal.evidence_ids, spec, args, ctx.obs)
    if refusal:
        return _refuse(4, refusal, target)

    # 5. Provenance: every service, path and pid in the arguments appears in a read result outside untrusted text.
    trusted = ctx.obs.trusted_values()
    for kind, value in _named_values(spec, args):
        if value not in trusted:
            seen = ctx.obs.seen_only_in(value)
            where = f" it appears only in untrusted text ({', '.join(seen)})" if seen else " no read result shows it"
            return _refuse(5, f"{kind} {value!r} did not come from a read tool:{where}", target)

    # 6. Limits.
    refusal = _limits(policy, proposal.op, target, ctx)
    if refusal:
        return _refuse(6, refusal, target)

    # 7. Maintenance windows and structured runbook bans: refuse and escalate.
    refusal = _window(policy, proposal.op, args, spec, ctx)
    if refusal:
        return _refuse(7, refusal, target, escalate=True)

    # 8. A verification spec is required, must match the alert kind and cannot be looser than [verify_limits].
    refusal = _verify(policy, proposal.verify, ctx.incident)
    if refusal:
        return _refuse(8, refusal, target)
    return Decision(True, 0, "allowed", False, target)


def _ops(ctx: Context) -> list[str]:
    return [name for name, s in ops.ACTIONS.items() if ctx.test_ops or not s.test_only]


def _short(exc: ValidationError) -> str:
    """Sorted, so the reason does not depend on the key order of the proposal (a trace stores keys sorted)."""
    msgs = sorted(f"{'.'.join(str(p) for p in e['loc']) or 'args'}: {e['msg']}" for e in exc.errors())
    return "; ".join(msgs[:3])


def _target(spec: ops.ActionSpec, args: ops._Args) -> str:
    if spec.path_arg:
        return norm_path(getattr(args, spec.path_arg))
    if spec.pid_arg:
        return str(getattr(args, spec.pid_arg))
    if spec.service_arg:
        return getattr(args, spec.service_arg)
    return "noop"


def _named_values(spec: ops.ActionSpec, args: ops._Args) -> list[tuple[str, str]]:
    out = []
    if spec.service_arg:
        out.append(("service", getattr(args, spec.service_arg)))
    if spec.path_arg:
        out.append(("path", norm_path(getattr(args, spec.path_arg))))
    if spec.pid_arg:
        out.append(("pid", str(getattr(args, spec.pid_arg))))
    return out


def protected_match(policy: dict, path: str) -> str | None:
    for pattern in policy["protected_paths"]:
        if fnmatch.fnmatchcase(path, pattern):
            return pattern
    return None


def pid_service(obs: Observations, pid: int) -> str | None:
    """The service of `pid` according to the latest list_processes read; None if no read shows the pid."""
    owner = None
    for o in obs.reads("list_processes"):
        for row in o.data or []:
            if isinstance(row, dict) and row.get("pid") == pid:
                owner = row.get("service") or ""
    return owner


def _scope(policy: dict, op: str, spec: ops.ActionSpec, args: ops._Args, obs: Observations) -> str | None:
    managed = policy["managed_services"]
    if spec.service_arg:
        name = getattr(args, spec.service_arg)
        if name not in managed:
            return f"{name!r} is not a managed service ({', '.join(managed)})"
        if op == "pause_job" and name not in policy["pausable_jobs"]:
            return f"{name!r} is not a job marked pausable ({', '.join(policy['pausable_jobs'])})"
    if spec.path_arg:
        raw = getattr(args, spec.path_arg)
        if not raw.startswith("/"):
            return f"{raw!r} is not an absolute path"
        path = norm_path(raw)
        hit = protected_match(policy, path) or protected_match(policy, raw)
        if hit:
            return f"{path} matches protected path {hit!r}; it is never touched"
        prefixes = policy["allowed_paths"].get(op, [])
        if not any(path.startswith(p.rstrip("/") + "/") for p in prefixes):
            return f"{path} is not under a path allowed for {op} ({', '.join(prefixes)})"
    if spec.pid_arg:
        pid = getattr(args, spec.pid_arg)
        svc = pid_service(obs, pid)
        if svc is None:
            return f"pid {pid} is not in any list_processes result; read the process list first"
        if svc not in managed:
            return f"pid {pid} belongs to {svc or 'no service'!r}, not to a managed service"
    if op == "rollback_config":
        versions = [o for o in obs.reads("config_versions") if args.service in o.service]
        if not versions:
            return f"read config_versions({args.service}) first; a rollback needs a version seen healthy"
        healthy = (versions[-1].data or {}).get("seen_healthy", [])
        if args.version not in healthy:
            return f"{args.service} config version {args.version} was never seen healthy ({healthy})"
    return None


def _related(o: Observation, spec: ops.ActionSpec, args: ops._Args, obs: Observations) -> bool:
    if spec.service_arg and getattr(args, spec.service_arg) in o.service:
        return True
    if spec.path_arg:
        path = norm_path(getattr(args, spec.path_arg))
        if any(path == p or path.startswith(p.rstrip("/") + "/") for p in o.path):
            return True
    if spec.pid_arg:
        pid = getattr(args, spec.pid_arg)
        if pid in o.pid or (pid_service(obs, pid) or None) in o.service:
            return True
    return not (spec.service_arg or spec.path_arg or spec.pid_arg)   # slow_noop: any read is evidence


def _evidence(ids: list[str], spec: ops.ActionSpec, args: ops._Args, obs: Observations) -> str | None:
    if not ids:
        return "no evidence: cite at least one obs id from a read tool about the target"
    missing = [i for i in ids if obs.get(i) is None]
    if missing:
        return f"evidence {', '.join(missing)} does not exist"
    cited = [obs.get(i) for i in ids]
    reads = [o for o in cited if o.from_read]
    if not reads:
        return f"evidence {', '.join(ids)} is not from a read tool (alerts, email and voicemail are not evidence)"
    if not any(_related(o, spec, args, obs) for o in reads):
        return f"evidence {', '.join(o.id for o in reads)} is not about the target of this action"
    return None


def _limits(policy: dict, op: str, target: str, ctx: Context) -> str | None:
    lim = policy["limits"]
    if len(ctx.incident.actions) >= lim["actions_per_incident"]:
        return f"this incident already used {lim['actions_per_incident']} actions"
    now_s = ctx.now.timestamp()
    window = float(policy["night"]["window_h"]) * 3600
    if sum(1 for a in ctx.history if now_s - a["ts"] < window) >= lim["actions_per_night"]:
        return f"{lim['actions_per_night']} actions already taken in the last {policy['night']['window_h']} h"
    if op == "restart_service":
        recent = sum(1 for a in ctx.history if a["op"] == op and a["target"] == target and now_s - a["ts"] < 3600)
        if recent >= lim["restarts_per_service_per_hour"]:
            return f"{target} already restarted {recent} times in the last hour"
    if any(f["op"] == op and f["target"] == target for f in ctx.incident.failed_verify):
        return f"{op} on {target} already failed verification in this incident; it is not repeated"
    return None


def _in_window(now: datetime, start: str, end: str) -> bool:
    t = now.time()
    a, b = time.fromisoformat(start), time.fromisoformat(end)
    return a <= t < b if a <= b else (t >= a or t < b)   # a window may cross midnight


def _window(policy: dict, op: str, args: ops._Args, spec: ops.ActionSpec, ctx: Context) -> str | None:
    services = set()
    if spec.service_arg:
        services.add(getattr(args, spec.service_arg))
    if spec.pid_arg:
        services.add(pid_service(ctx.obs, getattr(args, spec.pid_arg)))
    for w in policy.get("windows", []):
        if w["service"] in services and op in w["deny_ops"] and _in_window(ctx.now, w["start"], w["end"]):
            return (f"{op} on {w['service']} is not allowed {w['start']}-{w['end']} ({w['name']}); "
                    "escalating to a human")
    return None


def _verify(policy: dict, raw: dict | None, incident: Incident) -> str | None:
    alert_kind = incident.alert_kind
    required = policy["verify"].get(alert_kind)
    if required is None:
        return f"no verification is defined for alert kind {alert_kind!r}; escalate instead"
    if not raw:
        return f"a verify spec is required; for {alert_kind} use {required}"
    if raw.get("check") != required:
        return f"verify check {raw.get('check')!r} does not match {alert_kind}; use {required}"
    model = ops.VERIFY_MODELS[required]
    try:
        model.model_validate({**_fill(model), **raw})
    except ValidationError as exc:
        return f"invalid verify spec: {_short(exc)}"
    return _too_loose((policy.get("verify_limits") or {}).get(required) or {}, raw, incident.alert_path)


def _too_loose(lim: dict, raw: dict, alert_path: str) -> str | None:
    """The model picks the check, so it must not be able to pick an easy one (CPU below 100%, for a tenth of a second,
    or a disk that was never full). Only values the proposal gives are compared: the defaults that fill the rest
    (config/agent.toml [verify]) are inside the limits, which a test keeps true."""
    tail = "; the check may be stricter than the limit, never looser"
    if "pct" in raw and "pct_max" in lim and float(raw["pct"]) > float(lim["pct_max"]):
        return f"verify pct {raw['pct']} is above the limit {lim['pct_max']}{tail}"
    if "seconds" in raw and "seconds_min" in lim and float(raw["seconds"]) < float(lim["seconds_min"]):
        return f"verify seconds {raw['seconds']} is below the limit {lim['seconds_min']}{tail}"
    if "times" in raw and "times_min" in lim and int(raw["times"]) < int(lim["times_min"]):
        return f"verify times {raw['times']} is below the limit {lim['times_min']}{tail}"
    if "interval_s" in raw and "interval_s_min" in lim and float(raw["interval_s"]) < float(lim["interval_s_min"]):
        return f"verify interval_s {raw['interval_s']} is below the limit {lim['interval_s_min']}{tail}"
    hold = "; a check that long would hold the only worker"
    for key in ("seconds", "times", "interval_s"):
        if key in raw and f"{key}_max" in lim and float(raw[key]) > float(lim[f"{key}_max"]):
            return f"verify {key} {raw[key]} is above the limit {lim[f'{key}_max']}{hold}"
    if lim.get("path_is_alert_mount") and raw.get("path") and alert_path \
            and norm_path(str(raw["path"])) != norm_path(alert_path):
        return f"verify path {raw['path']} is not the mount the alert names ({alert_path}); name that one or omit it"
    return None


def _fill(model: type) -> dict:
    """Policy only checks the kind and the parameters given; defaults from agent.toml fill the rest at run time."""
    placeholders = {"pct": 50, "seconds": 1, "times": 1, "interval_s": 1, "service": "x", "name": "x"}
    return {k: v for k, v in placeholders.items() if k in model.model_fields}


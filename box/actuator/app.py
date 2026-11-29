"""Actuator HTTP API (PRD 4.3, 4.8): typed read operations, reversible actions behind a lease, undo, HALT.

There is no route that resumes after a HALT: only the box CLI (root inside the box) can do that.
"""

from __future__ import annotations

import secrets
import time
from typing import Annotated

from fastapi import Body, Depends, FastAPI, Header, HTTPException
from pydantic import ValidationError

from actuator import config, guard, ops, plans, reads, runner
from actuator.auth import configured_token, token_ok
from actuator.state import State

app = FastAPI(title="nightshift-actuator", docs_url=None, redoc_url=None, openapi_url=None)


class Runtime:
    def __init__(self, settings: config.Settings):
        self.settings = settings
        self.state = State(settings.state_dir, float(settings.policy["lease"]["ttl_s"]))

    def ctx(self, action_id: str) -> dict:
        stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + action_id[-6:]
        return {"paths": self.settings.paths, "action_id": action_id, "stamp": stamp}


_runtime: Runtime | None = None


def configure(settings: config.Settings) -> Runtime:
    global _runtime
    _runtime = Runtime(settings)
    return _runtime


def runtime() -> Runtime:
    return _runtime or configure(config.load())


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    if not token_ok(authorization, configured_token()):
        raise HTTPException(status_code=401, detail="missing or wrong actuator token")


Auth = [Depends(require_token)]
LeaseHeader = Annotated[str | None, Header(alias="X-Lease")]
Args = Annotated[dict | None, Body()]


def _parse(models: dict, op: str, args: dict | None):
    model = models.get(op)
    if model is None:
        raise HTTPException(404, {"refused": True, "rule": "known_op", "reason": f"unknown operation {op!r}"})
    try:
        return model.model_validate(args or {})
    except ValidationError as exc:
        raise HTTPException(422, {"refused": True, "rule": "schema", "reason": exc.errors(include_url=False)}) from exc


def _lease(rt: Runtime, lease_id: str | None):
    if rt.state.halted():
        raise HTTPException(423, {"refused": True, "rule": "halt", "reason": "the actuator is halted"})
    lease = rt.state.valid(lease_id)
    if lease is None:
        raise HTTPException(403, {"refused": True, "rule": "lease", "reason": "no valid lease (missing or expired)"})
    return lease


@app.get("/health")
def health() -> dict:
    # Health says whether the actuator can accept work: without a token it refuses everything.
    return {"ok": True, "service": "actuator", "token_configured": configured_token() is not None}


@app.get("/whoami", dependencies=Auth)
def whoami() -> dict:
    return {"caller": "agent"}


@app.get("/status", dependencies=Auth)
def status() -> dict:
    rt = runtime()
    running = [{"action_id": r.action_id, "op": r.op, "started": r.started} for r in rt.state.running.values()]
    return {"halted": rt.state.halted(), "leases": len(rt.state.leases), "running": running,
            "test_ops": rt.settings.test_ops}


@app.post("/lease", dependencies=Auth)
def lease(incident: Annotated[str, Body(embed=True, min_length=1, max_length=128)]) -> dict:
    rt = runtime()
    granted = rt.state.grant(incident)
    if granted is None:
        raise HTTPException(423, {"refused": True, "rule": "halt",
                                  "reason": "halted: no new leases until resumed in the box"})
    return {"lease": granted.lease_id, "incident": incident, "expires_at": granted.expires_at, "ttl_s": rt.state.ttl_s}


@app.post("/lease/renew", dependencies=Auth)
def renew(x_lease: LeaseHeader = None) -> dict:
    rt = runtime()
    _lease(rt, x_lease)
    renewed = rt.state.renew(x_lease)
    return {"lease": renewed.lease_id, "expires_at": renewed.expires_at}


def halt_box(rt: Runtime, reason: str, undo: bool, by: str) -> dict:
    """HALT first (leases revoked, running operations killed), then, in "stop and undo" mode, revert the current
    incident in reverse order. The undo runs here in the box with no lease: it is the actuator's own step."""
    cancelled = rt.state.halt(reason)
    rt.state.record({"kind": "halt", "ts": time.time(), "reason": reason, "cancelled": cancelled, "undo": undo,
                     "by": by})
    out = {"halted": True, "cancelled": cancelled}
    if undo:
        out["undo"] = undo_incident(rt, None, by)
    return out


@app.post("/halt", dependencies=Auth)
def halt(reason: Annotated[str, Body(embed=True, max_length=200)] = "stop",
         undo: Annotated[bool, Body(embed=True)] = False,
         by: Annotated[str, Body(embed=True, max_length=64)] = "agent") -> dict:
    return halt_box(runtime(), reason, undo, by)


@app.post("/read/{op}", dependencies=Auth)
def read(op: str, args: Args = None) -> dict:
    rt = runtime()
    parsed = _parse(ops.READ_ARGS, op, args)
    refusal = ops.check_read(rt.settings, op, parsed)
    if refusal:
        raise HTTPException(403, refusal.as_dict())
    try:
        return reads.READS[op](rt.settings, **parsed.model_dump())
    except LookupError as exc:
        raise HTTPException(403, exc.args[0].as_dict()) from exc


def _act(rt: Runtime, op: str, args: dict | None, lease_id: str | None) -> dict:
    lease = _lease(rt, lease_id)
    if op == "slow_noop" and not rt.settings.test_ops:
        raise HTTPException(404, {"refused": True, "rule": "known_op", "reason": "slow_noop exists only in test mode"})
    parsed = _parse(ops.ACTION_ARGS, op, args)
    kwargs, target, labels, refusal = ops.check_action(rt.settings, op, parsed)
    refusal = refusal or guard.rate(
        rt.settings, rt.state.history(), op, target, lease.lease_id)
    if refusal:
        rt.state.record({"kind": "refused", "ts": time.time(), "op": op, "target": target, **refusal.as_dict()})
        raise HTTPException(403, refusal.as_dict())
    action_id = "act-" + secrets.token_hex(6)
    ctx = rt.ctx(action_id)
    try:
        planned = plans.plan(ctx, op, kwargs)
    except (OSError, KeyError) as exc:  # nothing to plan from (pid gone, link missing): the effect fails the same way
        planned = {"op": "none", "args": {"note": f"no undo could be planned: {exc}"}}
    rt.state.record({"kind": "action", "action_id": action_id, "op": op, "args": kwargs, "target": target,
                     "lease": lease.lease_id, "incident": lease.incident, "ts": time.time(), "undo_planned": planned})
    timeout = float(rt.settings.policy["ops"]["timeout_s"])
    out = runner.run(rt.state, action_id, "effect", op, kwargs, ctx, timeout)
    rt.state.record({"kind": "result", "action_id": action_id, "ts": time.time(), **out})
    return {"action_id": action_id, "op": op, "labels": labels, **out}


@app.post("/act/{op}", dependencies=Auth)
def act(op: str, args: Args = None, x_lease: LeaseHeader = None) -> dict:
    return _act(runtime(), op, args, x_lease)


def undo_action(rt: Runtime, action_id: str, by: str, during_halt: bool = False) -> dict:
    """Run the undo record of one action. Used by POST /undo (with a lease) and by the box CLI (stop --undo).
    A completed action uses the undo its effect returned. During a HALT, an action that was killed (or has no result
    yet) uses the undo planned before its effect ran, because the effect may have landed (ADR 0015)."""
    done = rt.state.outcome(action_id)
    planned = (rt.state.find(action_id) or {}).get("undo_planned")
    if done is not None and done.get("status") == "done" and done.get("undo"):
        rec, kind = done["undo"], "reported"
    elif during_halt and planned and plans.needs_planned_undo(done):
        rec, kind = planned, "planned"
    else:
        return {"action_id": action_id, "status": "failed", "error": "no completed action with an undo record"}
    if rt.state.undone(action_id):
        return {"action_id": action_id, "status": "done", "result": "already undone"}
    out = runner.run(rt.state, action_id + "-undo", "undo", rec["op"], rec["args"], rt.ctx(action_id + "u"),
                     float(rt.settings.policy["ops"]["timeout_s"]), during_halt)
    rt.state.record({"kind": "undo", "undo_of": action_id, "by": by, "ts": time.time(), "op": rec["op"],
                     "undo_from": kind, **out})
    return {"action_id": action_id, "undo_op": rec["op"], "undo_from": kind, **out}


@app.post("/undo", dependencies=Auth)
def undo(action_id: Annotated[str, Body(embed=True, max_length=64)], x_lease: LeaseHeader = None) -> dict:
    rt = runtime()
    _lease(rt, x_lease)
    return undo_action(rt, action_id, by="agent")


def undo_incident(rt: Runtime, incident: str | None, by: str) -> dict:
    """Undo every completed action of one incident (default: the incident of the latest action), newest first, and
    every action the HALT killed or that has no result yet (its planned undo, ADR 0015). Only called by halt_box,
    after the HALT: nothing new can start, so these undos may run while halted."""
    log = rt.state.history()
    actions = [e for e in log if e.get("kind") == "action"]
    if incident is None:
        incident = actions[-1].get("incident", "") if actions else ""
    ids = [e["action_id"] for e in actions if e.get("incident") == incident]
    results = [undo_action(rt, aid, by, during_halt=True) for aid in reversed(ids)
               if _may_have_landed(rt.state.outcome(aid))]
    return {"incident": incident, "undone": results}


def _may_have_landed(outcome: dict | None) -> bool:
    return (outcome or {}).get("status") == "done" or plans.needs_planned_undo(outcome)

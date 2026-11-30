"""Live dashboard (PRD 4.9): the static page in `web/`, a JSON snapshot and a Server-Sent Events stream.
The page is plain HTML/JS with no build step. Everything shown comes from the running agent (kill switch state,
incident results, the hash-chained trace files, the spend ledger) and from the box watchdog through a typed
actuator read. Trace text can carry untrusted content (alert text, mail bodies): the page renders it as text only.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from nightshift_agent import morning
from nightshift_agent.actuator import ActuatorError, ActuatorRefused
from nightshift_agent.config import read_toml
from nightshift_agent.spend import Ledger
from nightshift_agent.trace import INCIDENT_ID

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _cut(value: object, limit: int) -> object:
    if isinstance(value, str) and len(value) > limit:
        return value[: limit - 1] + "…"
    return value


def compact(event: dict, limit: int) -> dict:
    """One trace line reduced to what the timeline shows (no evidence bodies, no usage blobs)."""
    kind = event.get("kind", "")
    out = {"seq": event.get("seq"), "ts": event.get("ts"), "kind": kind}
    if kind == "saw":
        out |= {"channel": event.get("channel"), "alert_kind": event.get("alert_kind"), "text": event.get("text")}
    elif kind == "llm":
        out |= {"model": event.get("model"), "stop_reason": event.get("stop_reason"), "error": event.get("error")}
    elif kind == "called":
        out |= {"op": event.get("op"), "args": event.get("args"), "read": event.get("read")}
    elif kind == "got":
        out |= {"op": event.get("op"), "ok": event.get("ok"),
                "error": event.get("error") or (event.get("refused") or {}).get("reason")}
    elif kind == "decided":
        prop, dec = event.get("proposal") or {}, event.get("decision") or {}
        out |= {"op": prop.get("op"), "args": prop.get("args"), "allowed": dec.get("allowed"),
                "rule": dec.get("rule"), "rule_name": dec.get("rule_name"), "reason": dec.get("reason")}
    elif kind == "verify":
        out |= {"check": (event.get("check") or {}).get("check"), "ok": event.get("ok"), "detail": event.get("detail")}
    elif kind == "undo":
        out |= {"op": event.get("op"), "ok": event.get("ok"), "detail": event.get("detail")}
    elif kind in ("escalate", "halt"):
        out |= {"reason": event.get("reason")}
    return {k: (json.dumps(v, sort_keys=True) if k == "args" and v is not None else _cut(v, limit))
            for k, v in out.items()}


def trace_file(trace_dir: str | Path, incident_id: str) -> Path | None:
    if not INCIDENT_ID.match(incident_id):
        return None
    found = sorted(Path(trace_dir).glob(f"*/{incident_id}.jsonl"))
    return found[-1] if found else None


def timeline(trace_dir: str | Path, incident_id: str, cfg: dict) -> list[dict]:
    path = trace_file(trace_dir, incident_id)
    if path is None:
        return []
    rows = []
    for line in path.read_text(errors="replace").splitlines()[-int(cfg["timeline_max"]):]:
        try:
            rows.append(compact(json.loads(line), int(cfg["text_max"])))
        except (ValueError, AttributeError):
            continue
    return rows


def spent_today(ledger: Ledger, now: float | None = None) -> float:
    if not ledger.path.exists():
        return 0.0
    day = datetime.fromtimestamp(now or time.time(), UTC).date()
    total = 0.0
    for line in ledger.path.read_text().splitlines():
        try:
            row = json.loads(line)
            if datetime.fromtimestamp(float(row["ts"]), UTC).date() == day:
                total += float(row.get("usd", 0))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return round(total, 4)


def world(rt) -> dict | None:
    """The watchdog's last sample, read through the actuator (typed read; no lease needed)."""
    try:
        data = rt.actuator.read("get_metrics", {}).get("data") or {}
    except (ActuatorError, ActuatorRefused, OSError):
        return None
    return {"sampled_at": data.get("sampled_at"), "sample": data.get("sample") or {},
            "active": data.get("active_alerts") or []}


def snapshot(rt, mode: str) -> dict:
    """Everything the live page needs, in one JSON object. `rt` is None when the worker is not running."""
    cfg = read_toml("agent")
    web = cfg["web"]
    ledger = Ledger.from_config(cfg)
    model = {"offline": "offline-playbook", "obedient": "obedient-test-planner"}.get(mode) \
        or os.environ.get("NIGHTSHIFT_MODEL", "").strip() or cfg["llm"]["model"]      # what the planner really runs
    base = {"mode": mode, "model": model,
            "spent_today_usd": spent_today(ledger), "limit_usd": ledger.limit_usd, "now": time.time()}
    if rt is None:
        return base | {"worker": False, "stopped": None, "stop": {}, "current": "", "queued": 0, "focus": "",
                       "timeline": [], "incidents": [], "world": None}
    results = [r.__dict__ for r in list(rt.results)][-int(web["incidents_max"]):]
    focus = rt.current or (results[-1]["incident_id"] if results else "")
    trace_dir = rt.deps.trace_dir
    return base | {"worker": True, "stopped": rt.kill.stopped(), "stop": rt.kill.last, "current": rt.current,
                   "queued": len(rt.intake.queue), "focus": focus,
                   "timeline": timeline(trace_dir, focus, web) if focus else [],
                   "incidents": list(reversed(results)), "world": world(rt)}


def router(get_rt: Callable[[], object], get_mode: Callable[[], str]) -> APIRouter:
    r = APIRouter()

    @r.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})

    @r.get("/api/state")
    def state() -> dict:
        return snapshot(get_rt(), get_mode())

    @r.get("/api/incident/{incident_id}")
    def incident(incident_id: str) -> dict:
        rt = get_rt()
        if rt is None or not INCIDENT_ID.match(incident_id):
            raise HTTPException(404, "unknown incident")
        rows = timeline(rt.deps.trace_dir, incident_id, read_toml("agent")["web"])
        if not rows:
            raise HTTPException(404, "no trace for this incident")
        return {"incident_id": incident_id, "timeline": rows}

    @r.get("/api/report")
    def morning_report(hours: float | None = None) -> dict:
        """The morning report as markdown (the dashboard page renders it as text)."""
        rt = get_rt()
        if rt is None:
            raise HTTPException(503, "the agent worker is not running")
        cfg = read_toml("agent")
        if hours is not None and not 0 < hours <= float(cfg["report"]["window_max_h"]):
            raise HTTPException(422, "hours out of range")
        return {"markdown": morning.report(cfg, rt.deps.trace_dir, hours)}

    @r.get("/api/events")
    async def events() -> StreamingResponse:
        web = read_toml("agent")["web"]

        async def stream():
            last, quiet = "", 0.0
            yield f"retry: {int(float(web['sse_every_s']) * 1000)}\n\n"
            while True:
                snap = await asyncio.to_thread(snapshot, get_rt(), get_mode())
                body = json.dumps({k: v for k, v in snap.items() if k != "now"}, sort_keys=True, default=str)
                if body != last:
                    last, quiet = body, 0.0
                    yield f"event: state\ndata: {json.dumps(snap, default=str)}\n\n"
                elif quiet >= float(web["heartbeat_s"]):
                    quiet = 0.0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(float(web["sse_every_s"]))
                quiet += float(web["sse_every_s"])

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return r

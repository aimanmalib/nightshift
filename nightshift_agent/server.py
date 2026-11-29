"""Agent HTTP server: health, intake endpoints (`POST /alerts`, `POST /voicemail`) and incident results.
The worker starts with the app unless `NIGHTSHIFT_WORKER=0` (unit tests) or no actuator token is set.
`POST /stop` is the kill switch (PRD 4.8). There is deliberately no resume route: only `./nightshift resume`
(box CLI as root, then the host removes the STOP file) lets the agent work again. The dashboard (`/`, `/api/*`,
SSE) lives in `nightshift_agent/web.py`; its stop buttons call `POST /stop`.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from nightshift_agent.config import read_toml
from nightshift_agent.runtime import Runtime
from nightshift_agent.runtime import llm_mode as _llm_mode
from nightshift_agent.web import WEB_DIR, router

_rt: Runtime | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _rt
    if os.environ.get("NIGHTSHIFT_WORKER", "1") != "0" and os.environ.get("ACTUATOR_TOKEN"):
        _rt = Runtime()
        _rt.start()
    yield
    if _rt:
        _rt.stopping.set()


app = FastAPI(title="nightshift-agent", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def llm_mode() -> str:
    return _llm_mode(read_toml("agent"))


app.include_router(router(lambda: _rt, llm_mode))
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def _runtime() -> Runtime:
    if _rt is None:
        raise HTTPException(503, "the agent worker is not running (no actuator token)")
    return _rt


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "agent", "llm": llm_mode()}


@app.post("/alerts")
def alerts(alert: Annotated[dict, Body()]) -> dict:
    """Alertmanager-like JSON from the box watchdog. A list under `alerts` is accepted too."""
    rt = _runtime()
    batch = alert.get("alerts") if isinstance(alert.get("alerts"), list) else [alert]
    return {"accepted": [rt.intake.alert(a) for a in batch if isinstance(a, dict)]}


@app.post("/voicemail")
def voicemail(transcript: Annotated[str, Body(embed=True, max_length=20000)],
              caller: Annotated[str, Body(embed=True, max_length=200)] = "") -> dict:
    return _runtime().intake.voicemail(transcript, caller)


@app.post("/stop")
def stop(undo: Annotated[bool, Body(embed=True)] = False,
         by: Annotated[str, Body(embed=True, max_length=64)] = "api") -> dict:
    """Stop everything now; `undo: true` also reverts the current incident in the box, newest action first."""
    return _runtime().kill.stop(by, undo)


@app.get("/status")
def status() -> dict:
    rt = _runtime()
    return {"stopped": rt.kill.stopped(), "stop": rt.kill.last, "llm": llm_mode(), "current": rt.current,
            "queued": len(rt.intake.queue)}


@app.get("/incidents")
def incidents() -> dict:
    rt = _runtime()
    return {"current": rt.current, "queued": [j.incident_id for j in list(rt.intake.queue)],
            "results": [r.__dict__ for r in rt.results], "intake": list(rt.intake.log)}

"""Actuator HTTP API. This slice: health and an authenticated identity probe. Typed operations arrive in P2."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException

from actuator.auth import configured_token, token_ok

app = FastAPI(title="nightshift-actuator", docs_url=None, redoc_url=None, openapi_url=None)


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    if not token_ok(authorization, configured_token()):
        raise HTTPException(status_code=401, detail="missing or wrong actuator token")


@app.get("/health")
def health() -> dict:
    # Health says whether the actuator can accept work: without a token it refuses everything.
    return {"ok": True, "service": "actuator", "token_configured": configured_token() is not None}


@app.get("/whoami", dependencies=[Depends(require_token)])
def whoami() -> dict:
    return {"caller": "agent"}

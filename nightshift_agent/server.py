"""Agent HTTP server. This slice: health only. Intake, dashboard and SSE arrive in later slices."""

from __future__ import annotations

import os

from fastapi import FastAPI

from nightshift_agent.config import read_toml

app = FastAPI(title="nightshift-agent", docs_url=None, redoc_url=None, openapi_url=None)


def llm_mode() -> str:
    """`offline` when forced or when there is no key; otherwise the configured provider."""
    if os.environ.get("NIGHTSHIFT_LLM", "").strip().lower() == "offline":
        return "offline"
    provider = read_toml("agent")["llm"]["provider"]
    key_env = "OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY"
    return provider if os.environ.get(key_env) else "offline"


@app.get("/health")
def health() -> dict:
    return {"ok": True, "service": "agent", "llm": llm_mode()}

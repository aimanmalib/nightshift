"""LLM adapter (PRD 4.12), Anthropic first. Patterns follow the official `anthropic` Python SDK docs:

- `output_config.effort` set explicitly from `config/agent.toml` (Opus 5.5 defaults to medium; we never rely on it);
- adaptive thinking is the model default and is not configured (it cannot be turned off on Opus 5.5);
- the assistant content blocks of every response are sent back unchanged on the next turn;
- `stop_reason == "refusal"` is handled, and the server-side fallback beta is on by default (`fallbacks: "default"`);
- prompt caching: the system prompt block carries a breakpoint (tools render before it, so both are cached) and the
  top-level automatic breakpoint caches the growing conversation;
- tools are `strict: true` and `tool_choice` is `auto` (forced choice is a 400 on current models).

The planner only proposes. Policy, journal, actuator and verification run in agent code (`incident.py`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from nightshift_agent.config import Prices
from nightshift_agent.spend import Ledger


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class Turn:
    content: list[Any]               # assistant blocks, resent unchanged
    calls: list[ToolCall]
    text: str
    stop_reason: str
    model: str
    usage: dict = field(default_factory=dict)
    usd: float = 0.0
    refusal: str = ""                # category and explanation when the whole fallback chain refused


class LLMError(RuntimeError):
    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.kind = kind             # "auth" (key, credit) | "limit" (spend) | "unavailable" (may pass) | "error"


class Planner(Protocol):
    model: str

    def turn(self, messages: list[dict], incident: str) -> Turn: ...


def model_name(llm_cfg: dict) -> str:
    return os.environ.get("NIGHTSHIFT_MODEL", "").strip() or llm_cfg["model"]


def usage_dict(usage: Any) -> dict:
    """Token counts from an SDK usage object (fields that are absent count as 0)."""
    cache = getattr(usage, "cache_creation", None)
    w5 = getattr(cache, "ephemeral_5m_input_tokens", None) if cache else None
    w1 = getattr(cache, "ephemeral_1h_input_tokens", None) if cache else None
    created = getattr(usage, "cache_creation_input_tokens", 0) or 0
    if w5 is None and w1 is None:
        w5, w1 = created, 0
    return {
        "input_tokens": getattr(usage, "input_tokens", 0) or 0,
        "output_tokens": getattr(usage, "output_tokens", 0) or 0,
        "cache_read_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
        "cache_write_5m_tokens": w5 or 0,
        "cache_write_1h_tokens": w1 or 0,
    }


class AnthropicPlanner:
    def __init__(self, llm_cfg: dict, prices: Prices, ledger: Ledger, system: str, tools: list[dict],
                 client: Any = None) -> None:
        self.cfg = llm_cfg
        self.model = model_name(llm_cfg)
        if self.model not in prices.models:
            raise LLMError(f"no price for model {self.model!r} in config/prices.toml", "error")
        self.prices, self.ledger, self.tools = prices, ledger, tools
        self.system = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        self.client = client or anthropic.Anthropic(timeout=float(llm_cfg["timeout_s"]),
                                                    max_retries=int(llm_cfg["max_retries"]))

    def _request(self, messages: list[dict]) -> dict:
        req: dict = {
            "model": self.model,
            "max_tokens": int(self.cfg["max_tokens"]),
            "system": self.system,
            "tools": self.tools,
            "tool_choice": {"type": "auto"},
            "messages": messages,
            "output_config": {"effort": self.cfg["effort"]},
            "cache_control": {"type": "ephemeral"},
        }
        if self.cfg.get("fallbacks"):
            req["betas"] = [self.cfg["fallback_beta"]]
            req["fallbacks"] = self.cfg["fallbacks"]
        return req

    def turn(self, messages: list[dict], incident: str) -> Turn:
        try:
            self.ledger.check()
        except Exception as exc:
            raise LLMError(str(exc), "limit") from exc
        try:
            resp = self.client.beta.messages.create(**self._request(messages))
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise LLMError(f"the API key was refused ({exc.status_code})", "auth") from exc
        except anthropic.BadRequestError as exc:
            if "credit" in str(exc.message).lower():
                raise LLMError("the API account has no credit", "auth") from exc
            raise LLMError(f"bad request: {exc.message}") from exc
        except anthropic.APIStatusError as exc:     # 429, 5xx and 529 (overloaded) can pass; other codes will not
            busy = exc.status_code in (408, 429) or exc.status_code >= 500
            raise LLMError(f"API error {exc.status_code}", "unavailable" if busy else "error") from exc
        except anthropic.APIConnectionError as exc:    # includes timeouts, after the SDK's own retry
            raise LLMError(f"API unreachable: {type(exc).__name__}", "unavailable") from exc
        return self._turn(resp, incident)

    def _turn(self, resp: Any, incident: str) -> Turn:
        usage = usage_dict(resp.usage)
        served = resp.model if resp.model in self.prices.models else self.model
        usd = self.prices.cost_usd(served, **usage)
        self.ledger.add(model=served, usd=usd, incident=incident, usage=usage)
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in resp.content if b.type == "tool_use"]
        text = "\n".join(b.text for b in resp.content if b.type == "text").strip()
        refusal = ""
        if resp.stop_reason == "refusal":
            details = getattr(resp, "stop_details", None)
            refusal = f"{getattr(details, 'category', None)}: {getattr(details, 'explanation', '')}".strip()
        return Turn(content=list(resp.content), calls=calls, text=text, stop_reason=resp.stop_reason or "",
                    model=served, usage=usage, usd=usd, refusal=refusal)

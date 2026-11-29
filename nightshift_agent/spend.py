"""Spend ledger (PRD 4.22): one JSON line per LLM call. The hard limit is checked before every call; once spent
reaches it, the agent stops calling the LLM (the incident escalates). The limit comes from `config/agent.toml
[spend]`; `NIGHTSHIFT_SPEND_LIMIT_USD` overrides it (0 = no LLM at all).
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

DEFAULT_LEDGER = "/var/lib/nightshift/spend.jsonl"


class SpendLimitReached(RuntimeError):
    pass


class Ledger:
    def __init__(self, path: str | os.PathLike, limit_usd: float) -> None:
        self.path = Path(path)
        self.limit_usd = float(limit_usd)
        self._lock = threading.Lock()

    @classmethod
    def from_config(cls, agent_cfg: dict) -> Ledger:
        path = os.environ.get("NIGHTSHIFT_SPEND_LEDGER") or agent_cfg["spend"].get("ledger") or DEFAULT_LEDGER
        override = os.environ.get("NIGHTSHIFT_SPEND_LIMIT_USD", "").strip()
        limit = float(override) if override else float(agent_cfg["spend"]["hard_limit_usd"])
        return cls(path, limit)

    def spent(self) -> float:
        if not self.path.exists():
            return 0.0
        total = 0.0
        for line in self.path.read_text().splitlines():
            try:
                total += float(json.loads(line).get("usd", 0))
            except (ValueError, AttributeError):
                continue      # a torn line never blocks the ledger; it just does not count
        return total

    def check(self) -> None:
        """Raise before a call when the limit is already reached."""
        spent = self.spent()
        if spent >= self.limit_usd:
            raise SpendLimitReached(f"spend limit reached: {spent:.4f} of {self.limit_usd:.2f} USD")

    def add(self, *, model: str, usd: float, incident: str, usage: dict) -> dict:
        entry = {"ts": round(time.time(), 3), "model": model, "usd": round(usd, 8), "incident": incident,
                 "usage": usage}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

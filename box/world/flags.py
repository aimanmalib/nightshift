"""Chaos flag files in /run/chaos. A flag carries its own deadline, so every chaos stops on its own."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


def flag_path(chaos_dir: str, kind: str) -> Path:
    return Path(chaos_dir) / f"{kind}.json"


def raise_flag(chaos_dir: str, kind: str, limit_s: float, now: float | None = None, **extra) -> dict:
    now = time.time() if now is None else now
    body = {"kind": kind, "started": now, "until": now + float(limit_s), **extra}
    path = flag_path(chaos_dir, kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(body))
    os.replace(tmp, path)
    return body


def read_flag(chaos_dir: str, kind: str, now: float | None = None) -> dict | None:
    """The flag body while it is live; None when absent, unreadable or past its deadline."""
    now = time.time() if now is None else now
    try:
        body = json.loads(flag_path(chaos_dir, kind).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(body, dict) or float(body.get("until", 0)) <= now:
        return None
    return body


def active(chaos_dir: str, kind: str, now: float | None = None) -> bool:
    return read_flag(chaos_dir, kind, now) is not None


def lower_all(chaos_dir: str) -> list[str]:
    """Remove every flag (used by reset). Returns the kinds that were present."""
    gone = []
    for path in sorted(Path(chaos_dir).glob("*.json")):
        gone.append(path.stem)
        path.unlink(missing_ok=True)
    return gone

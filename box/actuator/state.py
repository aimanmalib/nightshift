"""Actuator state: the halt flag, incident leases, the action log, and the operations running right now.

The halt flag is a file so it survives an actuator restart and so the box CLI (`./nightshift resume`, run as root
inside the box) can clear it. Nothing the agent can call over HTTP clears it (PRD 4.8).
Leases live in memory only: an actuator restart drops them, which fails closed.
"""

from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


def _write_json(path: Path, body: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(body))
    os.replace(tmp, path)


@dataclass
class Lease:
    lease_id: str
    incident: str
    expires_at: float


@dataclass
class Running:
    action_id: str
    op: str
    proc: subprocess.Popen
    started: float
    cancelled: bool = False


@dataclass
class State:
    folder: Path
    ttl_s: float
    leases: dict[str, Lease] = field(default_factory=dict)
    running: dict[str, Running] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    # ---- halt -------------------------------------------------------------------------------------------------
    @property
    def halt_file(self) -> Path:
        return self.folder / "halt.json"

    def halted(self) -> bool:
        """No halt file = not halted. One that exists but cannot be read or parsed counts as halted: fail closed."""
        try:
            return bool(json.loads(self.halt_file.read_text()).get("halted"))
        except FileNotFoundError:
            return False
        except (OSError, ValueError, AttributeError):
            return True

    def halt(self, reason: str, now: float | None = None) -> list[str]:
        """Revoke every lease, kill every running operation's process group. Returns the cancelled action ids."""
        _write_json(self.halt_file, {"halted": True, "reason": reason, "at": time.time() if now is None else now})
        with self.lock:
            self.leases.clear()
            victims = list(self.running.values())
            for run in victims:
                run.cancelled = True
        for run in victims:
            try:
                os.killpg(run.proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass  # it finished on its own a moment ago
        return [run.action_id for run in victims]

    def resume(self, who: str) -> None:
        """Only the box CLI calls this (root inside the box). There is no HTTP route to it."""
        _write_json(self.halt_file, {"halted": False, "resumed_by": who, "at": time.time()})

    # ---- leases -----------------------------------------------------------------------------------------------
    def grant(self, incident: str, now: float | None = None) -> Lease | None:
        now = time.time() if now is None else now
        if self.halted():
            return None
        lease = Lease("lease-" + secrets.token_hex(12), incident, now + self.ttl_s)
        with self.lock:
            self.leases[lease.lease_id] = lease
        return lease

    def valid(self, lease_id: str | None, now: float | None = None) -> Lease | None:
        now = time.time() if now is None else now
        if not lease_id or self.halted():
            return None
        with self.lock:
            lease = self.leases.get(lease_id)
            if lease and lease.expires_at <= now:
                del self.leases[lease_id]
                return None
            return lease

    def renew(self, lease_id: str | None, now: float | None = None) -> Lease | None:
        now = time.time() if now is None else now
        lease = self.valid(lease_id, now)
        if lease:
            lease.expires_at = now + self.ttl_s
        return lease

    # ---- action log -------------------------------------------------------------------------------------------
    @property
    def log_file(self) -> Path:
        return self.folder / "actions.jsonl"

    def record(self, entry: dict) -> None:
        """Append one line and fsync it: the log is what the rate limits and undo read back."""
        self.folder.mkdir(parents=True, exist_ok=True)
        with self.lock, open(self.log_file, "a") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def history(self) -> list[dict]:
        try:
            lines = self.log_file.read_text().splitlines()
        except OSError:
            return []
        return [json.loads(line) for line in lines if line.strip()]

    def find(self, action_id: str) -> dict | None:
        found = None
        for entry in self.history():
            if entry.get("action_id") == action_id and entry.get("kind") == "action":
                found = entry
        return found

    def undone(self, action_id: str) -> bool:
        return any(e.get("kind") == "undo" and e.get("undo_of") == action_id and e.get("status") == "done"
                   for e in self.history())

    def outcome(self, action_id: str) -> dict | None:
        found = None
        for entry in self.history():
            if entry.get("action_id") == action_id and entry.get("kind") == "result":
                found = entry
        return found

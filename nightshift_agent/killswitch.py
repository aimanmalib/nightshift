"""Kill switch, agent side (PRD 4.8). One stop for everything: the dashboard button, `POST /stop`, `./nightshift stop`
or the file `/run/nightshift/STOP`. Stopping:

1. writes the STOP file first (so the stop survives a restart and nothing can clear it from inside the agent),
2. sets the cancel event that the incident loop checks before every LLM turn, read, action and verify wait,
3. calls the actuator `POST /halt` (leases revoked, running operations killed and reported `cancelled`); in
   "stop and undo" mode the actuator then reverts the current incident in reverse order itself, without a lease.

The agent can stop itself but cannot resume itself: there is no resume method here and no route in the server. The
event clears only after an operator ran `./nightshift resume` (box CLI as root clears the HALT, and the host CLI
removes the STOP file) and the actuator reports it is no longer halted.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

from nightshift_agent.actuator import Actuator, ActuatorError, ActuatorRefused

log = logging.getLogger("nightshift")


class KillSwitch:
    def __init__(self, stop_file: str | Path, actuator: Actuator) -> None:
        self.file = Path(stop_file)
        self.actuator = actuator
        self.event = threading.Event()
        self.last: dict = {}
        self._lock = threading.Lock()
        if self.file.exists():          # stopped before a restart = still stopped
            self.event.set()
            self.last = self._read_file()

    def stopped(self) -> bool:
        return self.event.is_set()

    def stop(self, by: str, undo: bool = False) -> dict:
        with self._lock:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps({"by": by, "undo": undo, "at": time.time()}))
            self.event.set()
            try:
                halt = self.actuator.halt(f"stop by {by}", undo=undo, by=by)
            except (ActuatorError, ActuatorRefused) as exc:
                # The STOP file and the cancel event already hold the agent; the lease expires within its TTL.
                halt = {"halted": False, "error": str(exc)}
            self.last = {"by": by, "undo": undo, "at": time.time(), "halt": halt}
            log.warning("kill switch: stopped by %s (undo=%s): %s", by, undo, halt)
            return self.last

    def poll(self) -> None:
        """Called every second: a new STOP file stops; a cleared box plus a removed file lets the agent work again."""
        if self.file.exists():
            if not self.event.is_set():
                body = self._read_file()
                self.stop(str(body.get("by") or "file"), bool(body.get("undo")))
            return
        if self.event.is_set() and not self._actuator_halted():
            self.event.clear()
            self.last = {**self.last, "resumed_at": time.time()}
            log.warning("kill switch: the operator resumed the box; the agent may work again")

    def _actuator_halted(self) -> bool:
        try:
            return bool(self.actuator.status().get("halted"))
        except (ActuatorError, ActuatorRefused):
            return True                 # cannot tell = stay stopped

    def _read_file(self) -> dict:
        try:
            body = json.loads(self.file.read_text() or "{}")
        except (OSError, ValueError):
            return {"by": "file"}
        return body if isinstance(body, dict) else {"by": "file"}


def stop_file_path() -> Path:
    from nightshift_agent.config import read_toml

    return Path(os.environ.get("NIGHTSHIFT_STOP_FILE") or read_toml("agent")["killswitch"]["stop_file"])


def main(argv: list[str] | None = None) -> int:
    """Host CLI helper, run with `docker compose exec` by `./nightshift stop|resume`; the running agent never calls
    it. `set` writes the STOP file (the agent's watcher stops within a second); `clear` removes it after the box
    was resumed. Clearing alone does nothing while the actuator is halted."""
    cmd = (argv if argv is not None else sys.argv[1:])[:1]
    path = stop_file_path()
    if cmd == ["set"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"by": "cli", "undo": False, "at": time.time()}))
    elif cmd == ["clear"]:
        path.unlink(missing_ok=True)
    else:
        print("usage: python -m nightshift_agent.killswitch set|clear", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

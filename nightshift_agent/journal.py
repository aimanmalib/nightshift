"""Write-ahead undo journal (PRD 4.5, 4.7): the intent of an action is written and fsynced BEFORE the actuator is
called; the result (with the actuator's action id and undo record) after. Undo walks an incident's done actions
in reverse order. An intent without a result after a crash is "unknown": the agent escalates it, it never guesses.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


class Journal:
    def __init__(self, path: str | os.PathLike) -> None:
        self.path = Path(path)

    def _append(self, entry: dict) -> dict:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n"
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line.encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        return entry

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text().splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    break   # a torn last line (crash mid-write) ends the readable journal
        return out

    def intend(self, incident_id: str, op: str, args: dict, target: str, undo: str) -> str:
        """Record the intent; returns the journal id to pass to `done`/`failed`."""
        jid = f"j-{time.time_ns():x}"
        self._append({"kind": "intent", "jid": jid, "incident": incident_id, "op": op, "args": args,
                      "target": target, "undo": undo, "ts": time.time()})
        return jid

    def done(self, jid: str, action_id: str, undo_record: dict | None = None) -> None:
        self._append({"kind": "done", "jid": jid, "action_id": action_id, "undo_record": undo_record or {},
                      "ts": time.time()})

    def failed(self, jid: str, reason: str) -> None:
        """The actuator refused or the action failed: nothing to undo."""
        self._append({"kind": "failed", "jid": jid, "reason": reason, "ts": time.time()})

    def undone(self, jid: str, ok: bool, detail: str = "") -> None:
        self._append({"kind": "undone", "jid": jid, "ok": ok, "detail": detail, "ts": time.time()})

    def _state(self, incident_id: str | None) -> list[dict]:
        actions: dict[str, dict] = {}
        for e in self.entries():
            if e["kind"] == "intent":
                if incident_id is None or e["incident"] == incident_id:
                    actions[e["jid"]] = {**e, "state": "intent"}
            elif e["jid"] in actions:
                a = actions[e["jid"]]
                if e["kind"] == "done":
                    a.update(state="done", action_id=e["action_id"], undo_record=e["undo_record"])
                elif e["kind"] == "failed":
                    a.update(state="failed", reason=e["reason"])
                elif e["kind"] == "undone":
                    a.update(state="undone" if e["ok"] else "undo_failed", undo_detail=e["detail"])
        return list(actions.values())

    def to_undo(self, incident_id: str) -> list[dict]:
        """Done actions of the incident that are not undone yet, newest first (the order undo must run in)."""
        return [a for a in reversed(self._state(incident_id)) if a["state"] == "done"]

    def open_intents(self) -> list[dict]:
        """Intents with no outcome (the agent stopped between intent and result)."""
        return [a for a in self._state(None) if a["state"] == "intent"]

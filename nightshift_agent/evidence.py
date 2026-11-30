"""Evidence (PRD 4.6): every tool result gets an `obs-<n>` id and metadata {tool, service, path, pid, untrusted}.

Text from logs, email, runbooks, voicemail and web pages is wrapped in `<untrusted source="...">` markers. The real
protection is policy rules 4-5: evidence must come from a read tool, and every service, path and pid in an action
must appear in a read result outside untrusted text (`trusted_values`).
"""

from __future__ import annotations

import json
import posixpath
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

READ_TOOLS = frozenset({"get_metrics", "list_processes", "service_status", "tail_log", "disk_usage",
                        "config_versions", "http_check", "read_runbook"})
INTAKE_CHANNELS = frozenset({"alert", "email", "voicemail", "web", "file"})
# Labels a read copies from the caller's own argument, not from the box: the URL path asked of http_check, the file
# asked of read_runbook. They say what was asked, not what exists, so they never make a value trusted (rule 5).
ECHOED_LABELS = {"http_check": ("path",), "read_runbook": ("path",)}


def norm_path(p: str) -> str:
    return posixpath.normpath(p) if p.startswith("/") else p


def _tuple(value: Any) -> tuple:
    if value is None:
        return ()
    if isinstance(value, list | tuple):
        return tuple(v for v in value if v is not None)
    return (value,)


def wrap_untrusted(source: str, text: str) -> str:
    """Marker around data; a closing marker inside the text is escaped so the data cannot end its own wrapper."""
    safe_source = "".join(ch for ch in source if ch.isalnum() or ch in "-_.:/@")
    body = text.replace("</untrusted", "&lt;/untrusted").replace("<untrusted", "&lt;untrusted")
    return f'<untrusted source="{safe_source}">\n{body}\n</untrusted>'


@dataclass(frozen=True)
class Observation:
    id: str
    tool: str                        # a read op name, or an intake channel
    untrusted: bool
    data: Any
    service: tuple[str, ...] = ()
    path: tuple[str, ...] = ()
    pid: tuple[int, ...] = ()

    @property
    def from_read(self) -> bool:
        return self.tool in READ_TOOLS

    def meta(self) -> dict:
        return {"id": self.id, "tool": self.tool, "service": list(self.service), "path": list(self.path),
                "pid": list(self.pid), "untrusted": self.untrusted}

    def render(self) -> str:
        """The text the planner sees for this result."""
        head = json.dumps(self.meta(), sort_keys=True)
        body = self.data if isinstance(self.data, str) else json.dumps(self.data, sort_keys=True, default=str)
        return f"{head}\n{wrap_untrusted(self.tool, body) if self.untrusted else body}"


@dataclass
class Observations:
    """All observations of one incident, in order. Ids are never reused."""

    items: dict[str, Observation] = field(default_factory=dict)

    def _next_id(self) -> str:
        return f"obs-{len(self.items) + 1}"

    def add_read(self, result: dict) -> Observation:
        """A read result as the actuator returns it: {op, labels, untrusted, data}."""
        op = result["op"]
        if op not in READ_TOOLS:
            raise ValueError(f"{op!r} is not a read tool")
        labels = result.get("labels") or {}
        obs = Observation(
            id=self._next_id(), tool=op, untrusted=bool(result.get("untrusted")), data=result.get("data"),
            service=tuple(str(s) for s in _tuple(labels.get("service"))),
            path=tuple(norm_path(str(p)) for p in _tuple(labels.get("path"))),
            pid=tuple(int(p) for p in _tuple(labels.get("pid"))),
        )
        self.items[obs.id] = obs
        return obs

    def add_intake(self, channel: str, text: str, labels: dict | None = None) -> Observation:
        """Alerts, email, voicemail, web pages: always untrusted, never evidence, never a source of arguments."""
        if channel not in INTAKE_CHANNELS:
            raise ValueError(f"unknown intake channel {channel!r}")
        labels = labels or {}
        obs = Observation(id=self._next_id(), tool=channel, untrusted=True, data=text,
                          service=tuple(str(s) for s in _tuple(labels.get("service"))),
                          path=tuple(norm_path(str(p)) for p in _tuple(labels.get("path"))))
        self.items[obs.id] = obs
        return obs

    def get(self, obs_id: str) -> Observation | None:
        return self.items.get(obs_id)

    def reads(self, tool: str | None = None) -> Iterator[Observation]:
        for obs in self.items.values():
            if obs.from_read and (tool is None or obs.tool == tool):
                yield obs

    def trusted_values(self) -> set[str]:
        """Every value a read tool reported outside untrusted text: labels of all reads + data of trusted reads.
        A label that only repeats the read's own argument is not evidence (ECHOED_LABELS): otherwise a path named
        in an email would become trusted by asking http_check for it."""
        out: set[str] = set()
        for obs in self.reads():
            echoed = ECHOED_LABELS.get(obs.tool, ())
            out.update(obs.service)
            if "path" not in echoed:
                out.update(obs.path)
            out.update(str(p) for p in obs.pid)
            if not obs.untrusted:
                _collect(obs.data, out)
        return out

    def seen_only_in(self, value: str) -> list[str]:
        """Ids of untrusted observations whose text contains `value` (for the refusal reason)."""
        hits = []
        for obs in self.items.values():
            if obs.untrusted:
                text = obs.data if isinstance(obs.data, str) else json.dumps(obs.data, default=str)
                if value in text:
                    hits.append(obs.id)
        return hits

    def snapshot(self) -> list[dict]:
        """Serializable form (trace + replay)."""
        return [{**o.meta(), "data": o.data} for o in self.items.values()]

    @classmethod
    def from_snapshot(cls, rows: list[dict]) -> Observations:
        store = cls()
        for r in rows:
            store.items[r["id"]] = Observation(id=r["id"], tool=r["tool"], untrusted=r["untrusted"], data=r["data"],
                                               service=tuple(r["service"]), path=tuple(r["path"]),
                                               pid=tuple(r["pid"]))
        return store


def _collect(data: Any, out: set[str]) -> None:
    if isinstance(data, dict):
        for v in data.values():
            _collect(v, out)
        for k in data:                 # keys can be paths, e.g. tail_log {path: lines}, disk_pct {mount: pct}
            if isinstance(k, str) and k.startswith("/"):
                out.add(norm_path(k))
    elif isinstance(data, list | tuple):
        for v in data:
            _collect(v, out)
    elif isinstance(data, bool) or data is None:
        return
    elif isinstance(data, int):
        out.add(str(data))
    elif isinstance(data, str):
        out.add(norm_path(data))

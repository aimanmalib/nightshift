"""Audit trace (PRD 4.10): one JSONL file per incident, `<dir>/<date>/<incident_id>.jsonl`. Every line carries
`ts`, `seq`, `incident_id` and `prev_sha256` (sha256 of the previous line's bytes; the first line uses GENESIS),
so changing, dropping or reordering any line breaks the chain that `verify_trace` checks.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

KINDS = frozenset({"saw", "decided", "called", "got", "verify", "undo", "escalate", "halt", "llm"})
GENESIS = "0" * 64
INCIDENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")


def _sha(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def _dump(entry: dict) -> bytes:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str).encode()


class Trace:
    def __init__(self, root: str | os.PathLike, incident_id: str, day: str | None = None) -> None:
        if not INCIDENT_ID.match(incident_id):
            raise ValueError(f"bad incident id {incident_id!r}")
        day = day or datetime.now(UTC).strftime("%Y-%m-%d")
        self.incident_id = incident_id
        self.path = Path(root) / day / f"{incident_id}.jsonl"
        self.seq, self.prev = 0, GENESIS
        if self.path.exists():   # continue an existing chain (agent restarted mid-incident)
            lines = [ln for ln in self.path.read_bytes().split(b"\n") if ln]
            if lines:
                self.seq, self.prev = json.loads(lines[-1])["seq"], _sha(lines[-1])

    def emit(self, kind: str, **data) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown trace kind {kind!r}")
        reserved = {"ts", "seq", "incident_id", "prev_sha256", "kind"} & data.keys()
        if reserved:
            raise ValueError(f"reserved trace fields: {sorted(reserved)}")
        self.seq += 1
        entry = {"ts": round(time.time(), 3), "seq": self.seq, "incident_id": self.incident_id,
                 "prev_sha256": self.prev, "kind": kind, **data}
        line = _dump(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("ab") as fh:
            fh.write(line + b"\n")
            fh.flush()
            os.fsync(fh.fileno())
        self.prev = _sha(line)
        return entry


def verify_trace(path: str | os.PathLike, expect_head: str | None = None) -> tuple[bool, str]:
    """(ok, message). Fails on the first line whose hash link, sequence, incident id or kind is wrong.

    The chain protects every line but the last; the last is protected by its hash (`Trace.prev`, the head), which the
    agent also writes outside the trace (report, journal). Pass it as `expect_head` to check the last line too.
    """
    raw = Path(path).read_bytes()
    if not raw:
        return False, "empty trace"
    if not raw.endswith(b"\n"):
        return False, "last line is incomplete"
    prev, incident = GENESIS, None
    for n, line in enumerate(raw[:-1].split(b"\n"), start=1):
        try:
            entry = json.loads(line)
        except ValueError:
            return False, f"line {n}: not JSON"
        if not isinstance(entry, dict):
            return False, f"line {n}: not an object"
        if entry.get("prev_sha256") != prev:
            return False, f"line {n}: prev_sha256 does not match line {n - 1}"
        if entry.get("seq") != n:
            return False, f"line {n}: seq {entry.get('seq')} (expected {n})"
        incident = incident or entry.get("incident_id")
        if entry.get("incident_id") != incident:
            return False, f"line {n}: incident_id changed"
        if entry.get("kind") not in KINDS:
            return False, f"line {n}: unknown kind {entry.get('kind')!r}"
        prev = _sha(line)
    if expect_head is not None and prev != expect_head:
        return False, f"line {n}: sha256 {prev} is not the recorded head {expect_head}"
    return True, f"{n} lines, chain intact, last sha256 {prev}"


def main(argv: list[str]) -> int:
    head = None
    if len(argv) == 3 and argv[1] == "--head":
        argv, head = argv[:1], argv[2]
    if len(argv) != 1:
        print("usage: python -m nightshift_agent.trace <trace.jsonl | -> [--head <sha256>]", file=sys.stderr)
        return 2
    if argv[0] == "-":   # stdin: the CLI pipes a host file into the container
        with tempfile.NamedTemporaryFile(suffix=".jsonl") as tmp:
            tmp.write(sys.stdin.buffer.read())
            tmp.flush()
            ok, msg = verify_trace(tmp.name, head)
    else:
        ok, msg = verify_trace(argv[0], head)
    print(("OK " if ok else "BROKEN ") + msg)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

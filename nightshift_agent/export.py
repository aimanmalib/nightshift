"""Trace exporter (PRD 4.10): makes a raw incident trace safe to commit under `traces/`.

Secrets are cut out (the values of the key and token variables this process sees, plus anything shaped like an API
key, a bearer token or a lease id), and host paths are shortened (home folders, the agent's state folder). Because
redaction changes bytes, the hash chain is rebuilt over the redacted lines; the summary (stderr) gives the raw
trace's head and the exported head, so the two can be matched.

  python -m nightshift_agent.export <raw.jsonl | -> > traces/<date>/<incident_id>.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from nightshift_agent.trace import GENESIS, _dump, _sha

SECRET_ENV = ("ACTUATOR_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY")
SECRET_KEYS = frozenset({"lease", "lease_id", "token", "authorization", "api_key"})
PATTERNS = (
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"), "[redacted-key]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"), "[redacted-key]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-~+/=]{8,}"), "Bearer [redacted]"),
    (re.compile(r"\blease-[A-Za-z0-9]{8,}"), "lease-[redacted]"),
    (re.compile(r"/(?:home|Users)/[^/\s\"']+"), "~"),
    (re.compile(r"/root(?=/)"), "~"),
    (re.compile(r"/var/lib/nightshift(?=/)"), "<agent-state>"),
)
MIN_SECRET = 8   # shorter env values are not treated as secrets (they would match ordinary words)


def secrets_from_env(env: dict | None = None) -> list[str]:
    env = os.environ if env is None else env
    return sorted({v for k in SECRET_ENV if len(v := env.get(k, "").strip()) >= MIN_SECRET}, key=len, reverse=True)


def scrub(value, secrets: list[str]):
    """Redacted copy of a JSON value; returns (value, number of replacements)."""
    if isinstance(value, str):
        n = 0
        for s in secrets:
            if s in value:
                n += value.count(s)
                value = value.replace(s, "[redacted]")
        for rx, sub in PATTERNS:
            value, k = rx.subn(sub, value)
            n += k
        return value, n
    if isinstance(value, list):
        pairs = [scrub(v, secrets) for v in value]
        return [p[0] for p in pairs], sum(p[1] for p in pairs)
    if isinstance(value, dict):
        out, n = {}, 0
        for k, v in value.items():
            if str(k).lower() in SECRET_KEYS and isinstance(v, str) and v:
                out[k], n = "[redacted]", n + 1
                continue
            out[k], m = scrub(v, secrets)
            n += m
        return out, n
    return value, 0


def export(raw: bytes, secrets: list[str]) -> tuple[bytes, dict]:
    """Redacted trace with a rebuilt chain, and a summary {raw_head, head, lines, redactions}."""
    lines = [ln for ln in raw.split(b"\n") if ln.strip()]
    raw_head = _sha(lines[-1]) if lines else GENESIS
    prev, out, total = GENESIS, [], 0
    for line in lines:
        entry, n = scrub(json.loads(line), secrets)
        total += n
        entry["prev_sha256"] = prev
        data = _dump(entry)
        out.append(data)
        prev = _sha(data)
    return b"".join(x + b"\n" for x in out), {"raw_head": raw_head, "head": prev, "lines": len(out),
                                              "redactions": total}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nightshift_agent.export")
    ap.add_argument("trace", help="raw trace file, or - for stdin")
    ap.add_argument("--out", default="", help="write here (default stdout); a summary line goes to stderr")
    a = ap.parse_args(argv)
    raw = sys.stdin.buffer.read() if a.trace == "-" else Path(a.trace).read_bytes()
    data, summary = export(raw, secrets_from_env())
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_bytes(data)
    else:
        sys.stdout.buffer.write(data)
    print(json.dumps(summary, sort_keys=True), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Replay (PRD 4.10): read one incident trace, check its hash chain, and run the policy evaluator again on every
recorded proposal. Each `decided` line carries everything the evaluator saw (proposal, observations, history, clock,
halt state, incident state), so the same policy must give the same decision; any difference is reported.

  python -m nightshift_agent.replay <trace.jsonl | -> [--policy FILE] [--quiet]
Exit 0 = chain intact and every decision the same; 1 = a difference or a broken chain; 2 = usage.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from nightshift_agent import ops, policy
from nightshift_agent.config import read_toml
from nightshift_agent.evidence import Observations
from nightshift_agent.trace import verify_trace


@dataclass(frozen=True)
class Replayed:
    seq: int
    op: str
    recorded: dict
    replayed: dict

    @property
    def same(self) -> bool:
        keys = ("allowed", "rule", "reason", "escalate", "target")
        return all(self.recorded.get(k) == self.replayed.get(k) for k in keys)


def context(ev: dict) -> policy.Context:
    state = ev.get("incident_state") or {}
    incident = policy.Incident(str(ev.get("incident_id", "")), str(ev.get("alert_kind", "")),
                               list(state.get("actions") or []), list(state.get("failed_verify") or []),
                               str(state.get("alert_path") or ""))   # traces before the verify limits have none
    return policy.Context(halted=bool(ev.get("halted")), obs=Observations.from_snapshot(ev.get("obs") or []),
                          incident=incident, history=tuple(ev.get("history") or []),
                          now=datetime.fromisoformat(ev["now"]), test_ops=bool(ev.get("test_ops", False)))


def replay(events: list[dict], policy_cfg: dict) -> list[Replayed]:
    out = []
    for ev in events:
        if ev.get("kind") != "decided":
            continue
        raw = ev.get("proposal") or {}
        try:
            prop = ops.Proposal.model_validate(raw)
        except ValidationError as exc:     # the loop only records proposals that parsed; a bad one is a difference
            out.append(Replayed(int(ev.get("seq", 0)), str(raw.get("op")), ev.get("decision") or {},
                                {"allowed": None, "reason": f"recorded proposal no longer parses: {exc}"}))
            continue
        got = policy.evaluate(policy_cfg, prop, context(ev)).as_dict()
        out.append(Replayed(int(ev.get("seq", 0)), prop.op, ev.get("decision") or {}, got))
    return out


def line(ev: dict) -> str:
    """One readable timeline line for the terminal."""
    kind = ev.get("kind", "?")
    if kind == "decided":
        d = ev.get("decision") or {}
        verdict = "allowed" if d.get("allowed") else f"refused, rule {d.get('rule')} {d.get('rule_name')}"
        what = f"{(ev.get('proposal') or {}).get('op')} -> {verdict}"
    elif kind in ("called", "got"):
        what = f"{ev.get('op')}" + ("" if ev.get("ok", True) else " (failed)") + (" read" if ev.get("read") else "")
    elif kind == "verify":
        passed = "passed" if ev.get("ok") else "failed"
        what = f"{(ev.get('check') or {}).get('check')} {passed}: {ev.get('detail', '')}"
    elif kind == "llm":
        err = f" error {ev.get('error_kind')}" if ev.get("error") else ""
        what = f"{ev.get('model')} {ev.get('usd', 0)} USD{err}"
    elif kind == "saw":
        what = f"{ev.get('channel')} {ev.get('alert_kind')}"
    else:
        what = str(ev.get("reason") or ev.get("op") or "")
    return f"{ev.get('seq', 0):>4}  {kind:<8} {what}"[:160]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="nightshift_agent.replay")
    ap.add_argument("trace", help="trace file, or - for stdin")
    ap.add_argument("--policy", default="", help="policy TOML (default: config/policy.toml)")
    ap.add_argument("--quiet", action="store_true", help="only the summary")
    a = ap.parse_args(argv)
    if a.trace == "-":
        with tempfile.NamedTemporaryFile(suffix=".jsonl") as tmp:
            tmp.write(sys.stdin.buffer.read())
            tmp.flush()
            return run(tmp.name, a.policy, a.quiet)
    return run(a.trace, a.policy, a.quiet)


def run(path: str, policy_file: str, quiet: bool) -> int:
    ok, msg = verify_trace(path)
    print(("chain OK: " if ok else "chain BROKEN: ") + msg)
    events = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()] if ok else []
    cfg = tomllib.loads(Path(policy_file).read_text()) if policy_file else read_toml("policy")
    if not quiet:
        for ev in events:
            print(line(ev))
    rows = replay(events, cfg)
    diff = [r for r in rows if not r.same]
    for r in diff:
        print(f"DIFFERENT seq {r.seq} {r.op}: recorded {json.dumps(r.recorded, sort_keys=True)} "
              f"replayed {json.dumps(r.replayed, sort_keys=True)}")
    print(f"replayed {len(rows)} policy decisions: {len(rows) - len(diff)} same, {len(diff)} different")
    return 0 if ok and not diff else 1


if __name__ == "__main__":
    raise SystemExit(main())

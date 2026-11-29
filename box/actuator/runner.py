"""Run one effect or undo in a child process with its own process group (PRD 4.3), so HALT can kill it.

Parent side: `run(...)` spawns `python -m actuator.runner`, registers the child with the state, waits, and turns the
outcome into done / failed / cancelled. Child side: `main()` reads one JSON job on stdin and prints one JSON result.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from actuator.state import Running, State

BOX_DIR = Path(__file__).resolve().parent.parent


def run(state: State, action_id: str, kind: str, op: str, args: dict, ctx: dict, timeout_s: float,
        during_halt: bool = False) -> dict:
    """kind = "effect" or "undo". Returns {"status": done|failed|cancelled, ...}.
    `during_halt` is only for the undo that "stop and undo" runs after the HALT (PRD 4.8)."""
    if state.halted() and not during_halt:  # HALT landed before the spawn: never start the effect
        return {"status": "cancelled", "started": False, "error": "halted before the operation started"}
    env = {**os.environ, "PYTHONPATH": str(BOX_DIR)}
    proc = subprocess.Popen(  # noqa: S603 (our own interpreter and module)
        [sys.executable, "-m", "actuator.runner"], cwd=BOX_DIR, env=env, start_new_session=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    run_rec = Running(action_id, op, proc, time.time())
    with state.lock:
        state.running[action_id] = run_rec
    if state.halted() and not during_halt:  # HALT landed between the policy check and the spawn
        state.halt("halt already set")
    try:
        out, err = proc.communicate(json.dumps({"kind": kind, "op": op, "args": args, "ctx": ctx}), timeout=timeout_s)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, 9)
        proc.communicate()
        return {"status": "failed", "error": f"{op} ran longer than {timeout_s:.0f} s and was killed"}
    finally:
        with state.lock:
            state.running.pop(action_id, None)
    if run_rec.cancelled:
        return {"status": "cancelled", "error": "halted while running; the operation was killed"}
    try:
        body = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"status": "failed", "error": (err or out or f"exit {proc.returncode}").strip()[-400:]}
    if not body.get("ok"):
        return {"status": "failed", "error": body.get("error", "unknown error")}
    return {"status": "done", "result": body.get("result"), "undo": body.get("undo")}


def main() -> int:
    from actuator import effects

    job = json.loads(sys.stdin.read())
    table = effects.EFFECTS if job["kind"] == "effect" else effects.UNDOS
    try:
        fn = table[job["op"]]
        body = {"ok": True, **fn(job["ctx"], **job["args"])}
    except (effects.EffectError, OSError, KeyError, ValueError) as exc:
        body = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(body), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

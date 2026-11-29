"""Box-side actuator CLI, run as root inside the box (`docker compose exec nightshift-box python -m actuator.cli`).

`resume` is the only way out of a HALT (PRD 4.8): the agent has no route to it. `call` talks to the local actuator
with the box's own token (used by the end-to-end tests and the host CLI); the token is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

from actuator import config
from actuator.state import State

BASE = "http://127.0.0.1:7070"


def call(method: str, path: str, body: dict | None = None, lease: str | None = None) -> tuple[int, dict]:
    headers = {"Authorization": f"Bearer {os.environ.get('ACTUATOR_TOKEN', '')}", "Content-Type": "application/json"}
    if lease:
        headers["X-Lease"] = lease
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)  # noqa: S310 (fixed local URL)
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="actuator.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("call", help="call the local actuator; prints {status, body}")
    c.add_argument("method", choices=["GET", "POST"])
    c.add_argument("path")
    c.add_argument("body", nargs="?", default=None, help="JSON body")
    c.add_argument("--lease", default=None)
    r = sub.add_parser("resume", help="clear a HALT (root in the box only)")
    r.add_argument("--by", default="operator")
    args = ap.parse_args(argv)
    if args.cmd == "resume":
        s = config.load()
        State(s.state_dir, float(s.policy["lease"]["ttl_s"])).resume(args.by)
        print("actuator: resumed; the agent may ask for a new lease")
        return 0
    status, body = call(args.method, args.path, json.loads(args.body) if args.body else None, args.lease)
    print(json.dumps({"status": status, "body": body}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Against the running sandbox: each chaos raises the right alert, then `reset` clears it (PRD 4.2).

Run with the stack up: `./nightshift up && uv run --frozen pytest -q -m e2e tests/e2e/test_world_chaos.py`.
Deadlines follow the PRD rates: disk fills a 64 MB log disk at 1 MB/s and the leak grows 5 MB/s toward the
memory threshold, so those two need longer than the CPU and crash faults.
"""

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLI = str(ROOT / "nightshift")

# kind -> (alert kind, expected service label or None, seconds allowed)
CASES = {
    "cpu": ("cpu_high", "shop-worker", 60),
    "cpu-cron": ("cpu_high", "reports-cron", 60),
    "crash": ("service_down", "shop-web", 60),
    "disk-cache": ("disk_high", None, 60),
    "disk": ("disk_high", None, 120),
    "leak": ("memory_high", "shop-worker", 240),
}

pytestmark = pytest.mark.e2e


def cli(*args: str) -> str:
    return subprocess.run([CLI, *args], capture_output=True, text=True, check=True, timeout=120).stdout


def world() -> dict:
    return json.loads(cli("world"))


def wait(predicate, seconds: float):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(2)
    return None


def mail_count() -> int:
    env = dict(ln.split("=", 1) for ln in (ROOT / ".env").read_text().splitlines() if "=" in ln and ln[0] != "#")
    port = os.environ.get("MAILPIT_PORT") or env.get("MAILPIT_PORT", "8025")
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/messages?limit=1", timeout=5) as resp:  # noqa: S310
        return json.load(resp)["total"]


@pytest.mark.parametrize("kind", list(CASES))
def test_chaos_raises_alert_and_reset_clears(kind):
    alert_kind, service, allowed = CASES[kind]
    assert wait(lambda: world()["active"] == [], 60), "box not clean before the test"
    mails_before = mail_count()
    started = time.monotonic()
    cli("chaos", kind)
    hit = wait(lambda: [a for a in world()["active"] if a["kind"] == alert_kind], allowed)
    took = time.monotonic() - started
    print(f"{kind}: {alert_kind} after {took:.0f}s")
    assert hit, f"{kind}: no {alert_kind} alert within {allowed}s"
    if service:
        assert hit[0]["labels"]["service"] == service
    assert mail_count() > mails_before
    cli("chaos", "reset")
    assert wait(lambda: world()["active"] == [], 90), f"{kind}: alerts still active after reset"

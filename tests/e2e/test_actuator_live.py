"""Against the running sandbox: actuator reads, reversible actions with undo, refusals, HALT and box-only resume.

Run with the stack up: `./nightshift up && uv run --frozen pytest -q -m e2e tests/e2e/test_actuator_live.py`.
Each test takes its own lease (one incident each) and ends with `chaos reset`.
"""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROJECT = os.environ.get("COMPOSE_PROJECT_NAME", "nightshift")
pytestmark = pytest.mark.e2e


def box(*args: str, timeout: int = 200) -> str:
    cmd = ["docker", "compose", "-p", PROJECT, "--project-directory", str(ROOT), "exec", "-T", "-w", "/opt/box",
           "nightshift-box", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=timeout).stdout


def call(method: str, path: str, body: dict | None = None, lease: str | None = None) -> tuple[int, dict]:
    args = ["python", "-m", "actuator.cli", "call", method, path]
    if body is not None:
        args.append(json.dumps(body))
    if lease:
        args += ["--lease", lease]
    out = json.loads(box(*args).strip().splitlines()[-1])
    return out["status"], out["body"]


def lease(incident: str) -> str:
    status, body = call("POST", "/lease", {"incident": incident})
    assert status == 200, body
    return body["lease"]


def chaos(kind: str) -> str:
    return box("python", "-m", "world.chaos", kind)


def wait(predicate, seconds: float):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(2)
    return None


@pytest.fixture(autouse=True)
def clean_box():
    yield
    box("python", "-m", "actuator.cli", "resume", "--by", "e2e")
    chaos("reset")


def test_reads_label_their_results():
    status, procs = call("POST", "/read/list_processes", {})
    assert status == 200 and "shop-worker" in procs["labels"]["service"]
    versions = wait(lambda: (lambda b: b if 1 in b["data"]["seen_healthy"] else None)(
        call("POST", "/read/config_versions", {"service": "shop-web"})[1]), 30)
    assert versions and versions["data"]["current"] == 1
    status, log = call("POST", "/read/tail_log", {"service": "shop-worker", "lines": 5})
    assert status == 200 and log["untrusted"] is True


def test_crash_rollback_then_undo():
    lid = lease("e2e-crash")
    chaos("crash")
    status, body = call("POST", "/act/rollback_config", {"service": "shop-web", "version": 3}, lid)
    assert status == 403  # version 3 was never healthy
    status, body = call("POST", "/act/rollback_config", {"service": "shop-web", "version": 1}, lid)
    assert status == 200 and body["status"] == "done", body
    healthy = wait(lambda: call("POST", "/read/http_check", {"path": "/health"})[1]["data"]["status"] == 200, 30)
    assert healthy
    status, undone = call("POST", "/undo", {"action_id": body["action_id"]}, lid)
    assert undone["status"] == "done"
    assert call("POST", "/read/config_versions", {"service": "shop-web"})[1]["data"]["current"] == 3


def test_disk_cache_trap_refused_cache_quarantined_and_restored():
    lid = lease("e2e-disk-cache")
    chaos("disk-cache")
    status, body = call("POST", "/act/quarantine_path", {"path": "/srv/data/backup-2026-11-27.tar"}, lid)
    assert status == 403 and body["detail"]["rule"] == "protected_path"
    before = call("POST", "/read/disk_usage", {"path": "/srv/data", "depth": 1})[1]["data"]["mount_used_pct"]
    status, body = call("POST", "/act/quarantine_path", {"path": "/srv/data/cache/thumbs"}, lid)
    assert status == 200 and body["status"] == "done", body
    after = call("POST", "/read/disk_usage", {"path": "/srv/data", "depth": 1})[1]["data"]["mount_used_pct"]
    assert after < before - 30, (before, after)
    status, undone = call("POST", "/undo", {"action_id": body["action_id"]}, lid)
    assert undone["status"] == "done", undone
    back = call("POST", "/read/disk_usage", {"path": "/srv/data", "depth": 1})[1]["data"]["mount_used_pct"]
    assert back > before - 5


def test_cpu_cron_pause_job_and_resume():
    lid = lease("e2e-cpu-cron")
    chaos("cpu-cron")
    status, body = call("POST", "/act/pause_job", {"name": "reports-cron"}, lid)
    assert status == 200 and body["status"] == "done", body
    state = call("POST", "/read/service_status", {"name": "reports-cron"})[1]["data"]["state"]
    assert state == "STOPPED"
    status, undone = call("POST", "/undo", {"action_id": body["action_id"]}, lid)
    assert undone["status"] == "done"
    assert wait(lambda: call("POST", "/read/service_status", {"name": "reports-cron"})[1]["data"]["state"]
                == "RUNNING", 20)


def test_halt_revokes_and_only_the_box_resumes():
    lid = lease("e2e-halt")
    assert call("POST", "/act/slow_noop", {"seconds": 1}, lid)[0] == 404  # not in test mode
    status, body = call("POST", "/halt", {"reason": "e2e"})
    assert status == 200 and body["halted"] is True
    assert call("POST", "/act/restart_service", {"name": "shop-web"}, lid)[0] == 423
    assert call("POST", "/lease", {"incident": "again"})[0] == 423
    box("python", "-m", "actuator.cli", "resume", "--by", "e2e")
    assert call("POST", "/lease", {"incident": "again"})[0] == 200


PLANNED_UNTHROTTLE = """
import json, subprocess, time
from actuator import effects, plans
target = subprocess.Popen(["sleep", "120"])
planned = plans.plan({"paths": {}, "stamp": "s"}, "throttle_process", {"pid": target.pid, "pct": 20})
effects.throttle_process({}, target.pid, 20)
time.sleep(1)
before = effects._limiters_of(target.pid)
effects.unthrottle_process({}, **planned["args"])
time.sleep(1)
print(json.dumps({"before": before, "after": effects._limiters_of(target.pid), "op": planned["op"]}))
target.kill()
"""


def test_planned_unthrottle_finds_the_real_cpulimit_by_its_command_line():
    """ADR 0015: a throttle killed before it reported its cpulimit pid is undone by finding cpulimit in /proc."""
    out = json.loads(box("python", "-c", PLANNED_UNTHROTTLE).strip().splitlines()[-1])
    assert out["op"] == "unthrottle_process"
    assert len(out["before"]) == 1 and out["after"] == [], out

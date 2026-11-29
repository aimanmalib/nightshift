"""Every actuator action returns an undo record, and running it puts the box back (PRD 4.3)."""

import gzip
import json
import os
import subprocess
import time
from pathlib import Path

import pytest
from actuator import reads
from world import watchdog

from tests.unit.actuator_fixtures import AUTH


def _proc_state(pid: int) -> str:
    stat = Path(f"/proc/{pid}/stat").read_text()
    return stat[stat.rindex(")") + 2]


def _wait_state(pid, want, timeout=3.0):
    end = time.monotonic() + timeout
    while _proc_state(pid) != want and time.monotonic() < end:
        time.sleep(0.02)
    return _proc_state(pid)


def test_quarantine_and_undo(box):
    thumbs = box.path("data_dir", "cache", "thumbs")
    thumbs.mkdir(parents=True)
    (thumbs / "a.jpg").write_bytes(b"jpeg" * 100)
    headers = box.lease()
    r = box.act("quarantine_path", {"path": str(thumbs)}, headers).json()
    assert r["status"] == "done" and not thumbs.exists()
    moved = Path(r["result"]["to"])
    assert moved.is_relative_to(box.path("quarantine_dir")) and (moved / "a.jpg").exists()
    assert r["undo"]["op"] == "restore_path"
    u = box.undo(r["action_id"], headers).json()
    assert u["status"] == "done" and (thumbs / "a.jpg").read_bytes() == b"jpeg" * 100
    assert box.undo(r["action_id"], headers).json()["result"] == "already undone"


def test_rotate_log_and_undo_keeps_new_lines(box):
    debug = box.path("log_dir", "worker-debug.log")
    old = "".join(f"debug line {i}\n" for i in range(2000))
    debug.write_text(old)
    inode = debug.stat().st_ino
    headers = box.lease()
    r = box.act("rotate_log", {"service": "shop-worker"}, headers).json()
    assert r["status"] == "done" and debug.stat().st_size == 0
    gz = next(i["gz"] for i in r["result"]["rotated"] if i["log"] == str(debug))
    assert gzip.open(gz, "rt").read() == old and Path(gz).is_relative_to(box.path("quarantine_dir"))
    with open(debug, "a") as fh:
        fh.write("written after rotation\n")
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    assert debug.read_text() == old + "written after rotation\n"
    assert debug.stat().st_ino == inode  # the writer's file stays the same file


def test_rotate_with_nothing_to_rotate_fails_cleanly(box):
    r = box.act("rotate_log", {"service": "reports-cron"}, box.lease()).json()
    assert r["status"] == "failed" and "no non-empty log" in r["error"]


@pytest.fixture
def sleeper():
    proc = subprocess.Popen(["sleep", "30"])
    yield proc
    proc.kill()
    proc.wait()


def test_pause_process_and_undo(box, monkeypatch, sleeper):
    monkeypatch.setattr(reads, "owner", lambda _s, pid: "shop-worker" if pid == sleeper.pid else None)
    headers = box.lease()
    r = box.act("pause_process", {"pid": sleeper.pid}, headers).json()
    assert r["status"] == "done" and r["labels"] == {"service": "shop-worker", "pid": sleeper.pid}
    assert _wait_state(sleeper.pid, "T") == "T"
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    assert _wait_state(sleeper.pid, "S") == "S"


def test_throttle_and_undo_stops_the_limiter(box, monkeypatch, sleeper, tmp_path):
    fake = tmp_path / "bin" / "cpulimit"
    fake.write_text("#!/bin/sh\nexec sleep 30\n")
    fake.chmod(0o755)
    monkeypatch.setattr(reads, "owner", lambda _s, pid: "reports-cron")
    headers = box.lease()
    r = box.act("throttle_process", {"pid": sleeper.pid, "pct": 40}, headers).json()
    assert r["status"] == "done"
    limiter = r["undo"]["args"]["limiter"]
    os.kill(limiter, 0)  # running
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    end = time.monotonic() + 3
    while time.monotonic() < end and Path(f"/proc/{limiter}").exists() and _proc_state(limiter) != "Z":
        time.sleep(0.02)
    assert not Path(f"/proc/{limiter}").exists() or _proc_state(limiter) == "Z"


def test_pause_job_and_undo(box):
    headers = box.lease()
    r = box.act("pause_job", {"name": "reports-cron"}, headers).json()
    assert r["status"] == "done" and box.supervisor_calls() == ["stop reports-cron"]
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    assert box.supervisor_calls() == ["stop reports-cron", "start reports-cron"]


def test_restart_has_a_no_change_undo(box):
    headers = box.lease()
    r = box.act("restart_service", {"name": "shop-worker"}, headers).json()
    assert r["undo"]["op"] == "none"
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    assert box.supervisor_calls() == ["restart shop-worker"]


def test_rollback_config_only_to_a_version_seen_healthy_and_undo(box):
    link = box.path("shop_etc", "web.toml")
    os.replace(_symlink(link, "versions/web-3.toml"), link)  # what `chaos crash` does
    box.seen_healthy("shop-web", [1])
    headers = box.lease()
    r = box.act("rollback_config", {"service": "shop-web", "version": 2}, headers)
    assert r.status_code == 403 and "never seen healthy" in r.json()["detail"]["reason"]
    assert box.act("rollback_config", {"service": "shop-web", "version": 9}, headers).status_code == 403
    r = box.act("rollback_config", {"service": "shop-web", "version": 1}, headers).json()
    assert r["status"] == "done" and os.readlink(link) == "versions/web-1.toml"
    assert box.supervisor_calls() == ["restart shop-web"]
    assert box.undo(r["action_id"], headers).json()["status"] == "done"
    assert os.readlink(link) == "versions/web-3.toml"


def test_restart_of_a_fatal_service_counts_as_done(box):
    """Regression (e2e 29 Nov): supervisorctl prints "ERROR (not running)" before "started" for a FATAL program."""
    link = box.path("shop_etc", "web.toml")
    os.replace(_symlink(link, "versions/web-3.toml"), link)
    box.seen_healthy("shop-web", [1])
    box.mark("fatal")
    r = box.act("rollback_config", {"service": "shop-web", "version": 1}, box.lease()).json()
    assert r["status"] == "done", r
    assert box.act("restart_service", {"name": "shop-worker"}, box.lease("b")).json()["status"] == "done"


def test_rollback_puts_the_config_back_when_the_restart_fails(box):
    link = box.path("shop_etc", "web.toml")
    os.replace(_symlink(link, "versions/web-3.toml"), link)
    box.seen_healthy("shop-web", [1])
    box.mark("broken")
    r = box.act("rollback_config", {"service": "shop-web", "version": 1}, box.lease()).json()
    assert r["status"] == "failed" and "config put back" in r["error"]
    assert os.readlink(link) == "versions/web-3.toml"


def test_undo_of_a_rollback_restores_the_broken_link_even_if_it_will_not_start(box):
    link = box.path("shop_etc", "web.toml")
    os.replace(_symlink(link, "versions/web-3.toml"), link)
    box.seen_healthy("shop-web", [1])
    headers = box.lease()
    r = box.act("rollback_config", {"service": "shop-web", "version": 1}, headers).json()
    box.mark("broken")  # web-3 cannot start, as before the rollback
    u = box.undo(r["action_id"], headers).json()
    assert u["status"] == "done" and "as before the rollback" in u["result"]["restart"]
    assert os.readlink(link) == "versions/web-3.toml"


def _symlink(link: Path, target: str) -> Path:
    tmp = link.with_name(".test-link")
    tmp.symlink_to(target)
    return tmp


def test_undo_of_unknown_or_failed_action(box):
    headers = box.lease()
    assert box.undo("act-nope", headers).json()["status"] == "failed"
    assert box.client.post("/undo", json={"action_id": "act-nope"}, headers=AUTH).status_code == 403


def test_action_log_is_written_ahead(box):
    box.act("restart_service", {"name": "shop-web"}, box.lease())
    kinds = [json.loads(x)["kind"] for x in box.path("actuator_state", "actions.jsonl").read_text().splitlines()]
    assert kinds == ["action", "result"]


def test_watchdog_remembers_healthy_config_versions(box):
    cfg = box.s.world
    assert watchdog.current_config_versions(cfg) == {"shop-web": 1}
    assert watchdog.note_healthy(cfg, {"web_health_ok": False}) == {}
    assert watchdog.note_healthy(cfg, {"web_health_ok": True}) == {"shop-web": [1]}
    os.replace(_symlink(box.path("shop_etc", "web.toml"), "versions/web-3.toml"), box.path("shop_etc", "web.toml"))
    assert watchdog.note_healthy(cfg, {"web_health_ok": False}) == {"shop-web": [1]}
    assert reads.healthy_versions(box.s, "shop-web") == [1]

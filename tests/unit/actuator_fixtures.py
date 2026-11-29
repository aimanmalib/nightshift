"""Shared fixture: an actuator whose box lives in a temp folder, with a fake supervisorctl on PATH."""

import json
import os
from pathlib import Path

import pytest
from actuator import app as actuator_app
from actuator import config as act_config
from actuator import reads
from fastapi.testclient import TestClient
from world import setup

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "t" * 64
AUTH = {"Authorization": f"Bearer {TOKEN}"}


# Answers like the real supervisorctl. File "fatal" = the program is FATAL; file "broken" = it will not start;
# file "slow" = `stop` is logged (supervisord has the request) and then hangs before it answers.
FAKE_SUPERVISORCTL = """#!/bin/sh
shift 2
echo "$@" >> "{calls}"
if [ -e "{broken}" ]; then echo "$2: ERROR (spawn error)"; exit 7; fi
case "$1" in
  restart) if [ -e "{fatal}" ]; then echo "$2: ERROR (not running)"; else echo "$2: stopped"; fi; echo "$2: started" ;;
  start) echo "$2: started" ;;
  stop) if [ -e "{slow}" ]; then sleep 30; fi; echo "$2: stopped" ;;
esac
"""


class Box:
    def __init__(self, settings, client, calls: Path):
        self.s, self.client, self.calls = settings, client, calls

    @property
    def paths(self):
        return self.s.paths

    def path(self, key, *parts) -> Path:
        return Path(self.paths[key]).joinpath(*parts)

    def lease(self, incident="inc-1") -> dict:
        r = self.client.post("/lease", json={"incident": incident}, headers=AUTH)
        assert r.status_code == 200, r.text
        return {**AUTH, "X-Lease": r.json()["lease"]}

    def act(self, op, args, headers):
        return self.client.post(f"/act/{op}", json=args, headers=headers)

    def undo(self, action_id, headers):
        return self.client.post("/undo", json={"action_id": action_id}, headers=headers)

    def supervisor_calls(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def mark(self, name: str) -> None:
        """Make the fake supervisorctl report a FATAL program ("fatal"), a failing start ("broken") or hang in
        `stop` after the request is logged ("slow")."""
        (self.calls.parent / name).write_text("")

    def seen_healthy(self, service, versions):
        self.path("state_dir").mkdir(parents=True, exist_ok=True)
        self.path("state_dir", "healthy_versions.json").write_text(json.dumps({service: versions}))


def make_box(tmp_path, monkeypatch, test_ops=False) -> Box:
    base = act_config.load(str(ROOT / "config" / "world.toml"), str(ROOT / "config" / "policy.toml"))
    s = act_config.rebase(base, tmp_path / "box")
    s.test_ops = test_ops
    etc = Path(s.paths["shop_etc"]) / "versions"
    etc.mkdir(parents=True)
    for f in (ROOT / "box" / "etc" / "shop" / "versions").glob("web-*.toml"):
        (etc / f.name).write_text(f.read_text())
    setup.prepare(s.world)
    bindir, calls = tmp_path / "bin", tmp_path / "supervisorctl.calls"
    bindir.mkdir()
    fake = bindir / "supervisorctl"
    fake.write_text(FAKE_SUPERVISORCTL.format(calls=calls, fatal=tmp_path / "fatal", broken=tmp_path / "broken",
                                    slow=tmp_path / "slow"))
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("ACTUATOR_TOKEN", TOKEN)
    monkeypatch.setattr(reads, "owner", lambda _s, pid: None)
    actuator_app.configure(s)
    return Box(s, TestClient(actuator_app.app), calls)


@pytest.fixture
def box(tmp_path, monkeypatch):
    return make_box(tmp_path, monkeypatch)


@pytest.fixture
def test_box(tmp_path, monkeypatch):
    return make_box(tmp_path, monkeypatch, test_ops=True)

"""The CLI prepares .env without Docker: token generated once, file private, ports kept when free."""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _sandbox(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "nightshift", tmp_path / "scripts" / "nightshift")
    shutil.copy(ROOT / ".env.example", tmp_path / ".env.example")
    return tmp_path


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "COMPOSE_", "NIGHTSHIFT_"))}
    env["PATH"] = "/usr/bin:/bin"  # no docker on PATH: init-env must not need it
    return subprocess.run(["bash", str(root / "scripts" / "nightshift"), *args], env=env,
                          capture_output=True, text=True, timeout=30)


def _env(root: Path) -> dict[str, str]:
    lines = (root / ".env").read_text().splitlines()
    return dict(ln.split("=", 1) for ln in lines if "=" in ln and not ln.startswith("#"))


def test_init_env_creates_private_env_with_token(tmp_path):
    root = _sandbox(tmp_path)
    r = _run(root, "init-env")
    assert r.returncode == 0, r.stderr
    env = _env(root)
    assert re.fullmatch(r"[0-9a-f]{64}", env["ACTUATOR_TOKEN"])
    assert stat.S_IMODE((root / ".env").stat().st_mode) == 0o600
    assert env["NIGHTSHIFT_PORT"].isdigit() and 8080 <= int(env["NIGHTSHIFT_PORT"]) <= 8099
    assert env["MAILPIT_PORT"].isdigit() and 8025 <= int(env["MAILPIT_PORT"]) <= 8045


def test_init_env_keeps_existing_token(tmp_path):
    root = _sandbox(tmp_path)
    assert _run(root, "init-env").returncode == 0
    first = _env(root)["ACTUATOR_TOKEN"]
    assert _run(root, "init-env").returncode == 0
    env = _env(root)
    assert env["ACTUATOR_TOKEN"] == first
    token_lines = [ln for ln in (root / ".env").read_text().splitlines() if ln.startswith("ACTUATOR_TOKEN=")]
    assert len(token_lines) == 1


def test_unknown_command_exits_2(tmp_path):
    root = _sandbox(tmp_path)
    assert _run(root, "frobnicate").returncode == 2

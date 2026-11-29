"""Static guards on compose.yaml and the Dockerfiles (PRD 4.1, 4.2, 4.21)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = (ROOT / "compose.yaml").read_text()


def test_published_ports_bind_loopback_only():
    port_lines = [ln.strip() for ln in COMPOSE.splitlines() if re.match(r'\s*-\s*"[^"]*:\d+"\s*$', ln)]
    assert len(port_lines) == COMPOSE.count("ports:")
    for line in port_lines:
        assert line.strip('- "').startswith("127.0.0.1:"), line


def test_no_privileged_no_docker_socket_no_actuator_port():
    assert "privileged" not in COMPOSE
    assert "docker.sock" not in COMPOSE
    assert "7070:" not in COMPOSE


def test_box_limits_and_tmpfs():
    for needle in ('cpus: "1.0"', "mem_limit: 1g", "pids_limit: 256",
                   "/srv/data:size=128m", "/var/log/shop:size=64m", "/quarantine:size=128m"):
        assert needle in COMPOSE, needle


def test_images_pinned_and_no_volume_instruction():
    assert re.search(r"image: axllent/mailpit:[^@\s]+@sha256:[0-9a-f]{64}", COMPOSE)
    for dockerfile in (ROOT / "Dockerfile", ROOT / "box" / "Dockerfile"):
        text = dockerfile.read_text()
        assert re.search(r"^FROM python:3\.12-slim@sha256:[0-9a-f]{64}$", text, re.M), dockerfile
        assert not re.search(r"^VOLUME", text, re.M), dockerfile


def test_service_names_carry_project_prefix():
    services = re.findall(r"^  ([a-z0-9-]+):\s*$", COMPOSE, re.M)
    assert services and all(s.startswith("nightshift-") for s in services), services

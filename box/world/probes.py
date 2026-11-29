"""What the watchdog can see: cgroup CPU and memory, tmpfs fill, shop-web /health, supervisord states, processes.

Every reader takes its root path as an argument so tests can point it at a fake /proc or /sys tree.
"""

from __future__ import annotations

import os
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
PROC = Path("/proc")
CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def _read(path: Path) -> str:
    return path.read_text().strip()


def cpu_usage_s(cgroup: Path = CGROUP) -> float:
    """Total CPU seconds used by the box (cgroup v2 cpu.stat)."""
    for line in _read(cgroup / "cpu.stat").splitlines():
        key, _, value = line.partition(" ")
        if key == "usage_usec":
            return int(value) / 1e6
    raise ValueError("usage_usec missing from cpu.stat")


def cpu_quota(cgroup: Path = CGROUP) -> float:
    """CPUs the box may use: cpu.max quota/period, or every CPU when unlimited."""
    try:
        quota, period = _read(cgroup / "cpu.max").split()
    except (OSError, ValueError):
        return float(os.cpu_count() or 1)
    return float(os.cpu_count() or 1) if quota == "max" else int(quota) / int(period)


def memory_pct(cgroup: Path = CGROUP, proc: Path = PROC) -> float:
    current = int(_read(cgroup / "memory.current"))
    limit = _read(cgroup / "memory.max")
    if limit == "max":
        meminfo = dict(ln.split(":", 1) for ln in _read(proc / "meminfo").splitlines())
        limit_b = int(meminfo["MemTotal"].split()[0]) * 1024
    else:
        limit_b = int(limit)
    return 100.0 * current / limit_b


def disk_pct(mount: str) -> float:
    st = os.statvfs(mount)
    return 0.0 if not st.f_blocks else 100.0 * (st.f_blocks - st.f_bfree) / st.f_blocks


def http_ok(url: str, timeout: float) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (fixed local URL from config)
            return resp.status == 200
    except OSError:
        return False


def supervisor_states(conf: str) -> dict[str, tuple[str, int | None]]:
    """{program: (STATE, pid)} from `supervisorctl status` (exit code 3 just means something is not RUNNING)."""
    cmd = ["supervisorctl", "-c", conf, "status"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout  # noqa: S603,S607 (fixed program)
    return parse_supervisor(out)


def parse_supervisor(text: str) -> dict[str, tuple[str, int | None]]:
    states: dict[str, tuple[str, int | None]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        pid = None
        if "pid" in parts:
            try:
                pid = int(parts[parts.index("pid") + 1].rstrip(","))
            except (IndexError, ValueError):
                pid = None
        states[parts[0]] = (parts[1], pid)
    return states


@dataclass
class Proc:
    pid: int
    ppid: int
    name: str
    cpu_s: float
    rss_mb: float


def processes(proc: Path = PROC) -> dict[int, Proc]:
    out: dict[int, Proc] = {}
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = _read(entry / "stat")
            status = _read(entry / "status")
        except OSError:
            continue  # the process ended while we looked
        name = stat[stat.index("(") + 1 : stat.rindex(")")]
        fields = stat[stat.rindex(")") + 2 :].split()
        rss_kb = next((int(ln.split()[1]) for ln in status.splitlines() if ln.startswith("VmRSS:")), 0)
        out[int(entry.name)] = Proc(int(entry.name), int(fields[1]), name,
                                    (int(fields[11]) + int(fields[12])) / CLK_TCK, rss_kb / 1024)
    return out


def service_of(pid: int, procs: dict[int, Proc], program_pids: dict[int, str]) -> str | None:
    """Walk up the parent chain until a supervisord program's pid is found."""
    seen = set()
    while pid and pid not in seen:
        if pid in program_pids:
            return program_pids[pid]
        seen.add(pid)
        pid = procs[pid].ppid if pid in procs else 0
    return None

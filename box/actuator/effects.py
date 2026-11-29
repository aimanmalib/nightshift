"""Action effects and their undos. These run inside actuator.runner, a subprocess in its own process group, so a
HALT can kill one half-way (PRD 4.3). Every effect returns its undo record before anything else can change.

Nothing here deletes a file: quarantine moves, log rotation keeps the compressed copy, undo moves things back.
"""

from __future__ import annotations

import gzip
import os
import shutil
import signal
import struct
import subprocess
import time
from pathlib import Path

CHUNK = 1024 * 1024


class EffectError(RuntimeError):
    pass


def supervisorctl(ctx: dict, *args: str) -> str:
    cmd = ["supervisorctl", "-c", ctx["paths"]["supervisor_conf"], *args]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)  # noqa: S603,S607 (fixed program, checked args)
    out = (done.stdout + done.stderr).strip()
    if not succeeded(args[0], out):
        raise EffectError(f"supervisorctl {' '.join(args)}: {out}")
    return out


def succeeded(verb: str, out: str) -> bool:
    """Judge supervisorctl by what it says it did. `restart` of a FATAL program prints "ERROR (not running)" for
    the stop half and then "started": that is a success."""
    lines = out.splitlines()
    if verb in ("start", "restart"):
        return any(ln.endswith(": started") or "already started" in ln for ln in lines)
    if verb == "stop":
        return any(ln.endswith(": stopped") or "not running" in ln for ln in lines)
    return "ERROR" not in out


def start_time(pid: int) -> str | None:
    """Process start time (field 22 of /proc/<pid>/stat): tells a pid apart from a later process reusing it."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return stat[stat.rindex(")") + 2 :].split()[19]


def _signal(pid: int, sig: int) -> None:
    try:
        os.kill(pid, sig)
    except ProcessLookupError as exc:
        raise EffectError(f"pid {pid} is gone") from exc


# ---- effects ----------------------------------------------------------------------------------------------------
def restart_service(ctx: dict, name: str) -> dict:
    out = supervisorctl(ctx, "restart", name)
    return {"result": out, "undo": {"op": "none", "args": {"note": "restart does not change state"}}}


def pause_process(ctx: dict, pid: int) -> dict:
    born = start_time(pid)
    _signal(pid, signal.SIGSTOP)
    undo = {"op": "resume_process", "args": {"pid": pid, "born": born}}
    return {"result": f"pid {pid} stopped (SIGSTOP)", "undo": undo}


def throttle_process(ctx: dict, pid: int, pct: int) -> dict:
    born = start_time(pid)
    if born is None:
        raise EffectError(f"pid {pid} is gone")
    limiter = subprocess.Popen(  # noqa: S603 (fixed program, integer args)
        ["cpulimit", "-p", str(pid), "-l", str(pct), "-z"],  # noqa: S607 (apt package in the box image)
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    args = {"pid": pid, "born": born, "limiter": limiter.pid, "limiter_born": start_time(limiter.pid)}
    return {"result": f"pid {pid} limited to {pct}% by cpulimit pid {limiter.pid}",
            "undo": {"op": "unthrottle_process", "args": args}}


def pause_job(ctx: dict, name: str) -> dict:
    out = supervisorctl(ctx, "stop", name)
    return {"result": out, "undo": {"op": "resume_job", "args": {"name": name}}}


def _gzip_into(src: Path, dest: Path) -> int:
    size = 0
    with open(src, "rb") as fin, gzip.open(dest, "wb") as fout:
        while chunk := fin.read(CHUNK):
            fout.write(chunk)
            size += len(chunk)
    return size


def rotate_log(ctx: dict, service: str, files: list[str]) -> dict:
    """Compress each non-empty log of the service into the quarantine, then empty the original (keeps its inode)."""
    folder = Path(ctx["paths"]["quarantine_dir"]) / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    items, ts = [], ctx["stamp"]
    for name in files:
        src = Path(ctx["paths"]["log_dir"]) / name
        if not src.is_file() or src.stat().st_size == 0:
            continue
        dest = folder / f"{name}.{ts}.gz"
        part = dest.with_name(dest.name + ".part")
        size = _gzip_into(src, part)
        os.replace(part, dest)  # a .gz under its final name is always complete (the planned undo relies on it)
        with open(src, "r+b") as fh:
            fh.truncate(0)
        items.append({"gz": str(dest), "log": str(src), "bytes": size})
    if not items:
        raise EffectError(f"{service} has no non-empty log to rotate")
    freed = sum(i["bytes"] for i in items)
    return {"result": {"rotated": items, "freed_bytes": freed}, "undo": {"op": "restore_log", "args": {"items": items}}}


def _tree_bytes(path: Path) -> int:
    if path.is_file() or path.is_symlink():
        return path.lstat().st_size
    return sum(p.lstat().st_size for p in path.rglob("*") if p.is_file())


def _free_bytes(folder: Path) -> int:
    st = os.statvfs(folder)
    return st.f_bavail * st.f_frsize


def quarantine_path(ctx: dict, path: str) -> dict:
    src = Path(path)
    dest = Path(ctx["paths"]["quarantine_dir"]) / "files" / ctx["stamp"] / path.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    need = _tree_bytes(src)
    if need > _free_bytes(dest.parent):
        raise EffectError(f"quarantine has no room for {need} bytes; nothing moved")
    shutil.move(str(src), str(dest))
    return {"result": {"moved": path, "to": str(dest), "bytes": need},
            "undo": {"op": "restore_path", "args": {"src": str(dest), "dst": path}}}


def _point(link: Path, target: str, stamp: str) -> None:
    tmp = link.with_name(f".{link.name}.{stamp}.{os.getpid()}")
    tmp.symlink_to(target)
    os.replace(tmp, link)


def rollback_config(ctx: dict, service: str, link: str, target: str) -> dict:
    path = Path(ctx["paths"]["shop_etc"]) / link
    before = os.readlink(path)
    _point(path, target, ctx["stamp"])
    try:
        out = supervisorctl(ctx, "restart", service)
    except (EffectError, OSError, subprocess.SubprocessError) as exc:
        _point(path, before, ctx["stamp"] + "b")  # leave nothing half-done: the config goes back
        raise EffectError(f"{exc}; config put back to {before}") from exc
    return {"result": {"from": before, "to": target, "restart": out},
            "undo": {"op": "set_config", "args": {"service": service, "link": link, "target": before}}}


def slow_noop(ctx: dict, seconds: float) -> dict:
    """Test-only: waits, then leaves a marker. Killed half-way = no marker (the effect did not complete)."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(0.05)
    marker = Path(ctx["paths"]["actuator_state"]) / "noop" / f"{ctx['action_id']}.done"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("done\n")
    return {"result": {"slept_s": seconds, "marker": str(marker)}, "undo": {"op": "none", "args": {}}}


# ---- undos ------------------------------------------------------------------------------------------------------
def none(ctx: dict, **_: object) -> dict:
    return {"result": "nothing to undo"}


def _same_process(pid: int, born: str | None) -> None:
    if born is not None and start_time(pid) != born:
        raise EffectError(f"pid {pid} is no longer the process that was acted on; nothing to undo")


def resume_process(ctx: dict, pid: int, born: str | None = None) -> dict:
    _same_process(pid, born)
    _signal(pid, signal.SIGCONT)
    return {"result": f"pid {pid} continued (SIGCONT)"}


def _limiters_of(pid: int) -> list[int]:
    """cpulimit processes started by throttle_process for this pid, found by their exact command line."""
    found = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv[:3] == [b"cpulimit", b"-p", str(pid).encode()]:
            found.append(int(proc.name))
    return found


def unthrottle_process(ctx: dict, pid: int, limiter: int | None, born: str | None = None,
                       limiter_born: str | None = None) -> dict:
    """limiter None = the planned undo (ADR 0015): the throttle may have been killed before it reported its
    cpulimit pid, so any cpulimit for this pid is stopped."""
    if limiter is None:
        for lim in _limiters_of(pid):
            os.kill(lim, signal.SIGTERM)
    elif limiter_born is not None and start_time(limiter) == limiter_born:  # still our cpulimit, not a reused pid
        os.kill(limiter, signal.SIGTERM)
    if start_time(pid) is not None and (born is None or start_time(pid) == born):
        os.kill(pid, signal.SIGCONT)  # cpulimit may leave its target stopped
    return {"result": f"cpulimit {limiter} stopped; pid {pid} runs unlimited"}


def resume_job(ctx: dict, name: str) -> dict:
    return {"result": supervisorctl(ctx, "start", name)}


def _gz_size(path: Path) -> int:
    with open(path, "rb") as fh:
        fh.seek(-4, os.SEEK_END)
        return struct.unpack("<I", fh.read(4))[0]


def _was_rotated(gz: Path, log: Path) -> bool:
    """For a planned undo: the .gz exists only once complete; the log was emptied after it, and a log only grows,
    so a log at least as long as the copy was not emptied yet."""
    return gz.is_file() and (not log.exists() or log.stat().st_size < _gz_size(gz))


def restore_log(ctx: dict, items: list[dict], if_rotated: bool = False) -> dict:
    """Put the old lines back in front of whatever was written since. Refused when the disk has no room."""
    done = []
    for item in items:
        gz, log = Path(item["gz"]), Path(item["log"])
        if if_rotated and not _was_rotated(gz, log):
            continue
        need = _gz_size(gz)
        if need > _free_bytes(log.parent):
            raise EffectError(f"not enough space to restore {log} ({need} bytes); the copy stays at {gz}")
        since = log.read_bytes() if log.exists() else b""
        with gzip.open(gz, "rb") as fin, open(log, "r+b" if log.exists() else "wb") as fout:
            fout.seek(0)
            while chunk := fin.read(CHUNK):
                fout.write(chunk)
            fout.write(since)
        done.append(str(log))
    return {"result": {"restored": done}}


def restore_path(ctx: dict, src: str, dst: str, if_moved: bool = False) -> dict:
    if if_moved and (not os.path.lexists(src) or os.path.lexists(dst)):  # planned undo: the original never left
        return {"result": f"{dst} was not moved; nothing to put back"}
    if os.path.lexists(dst):
        raise EffectError(f"{dst} exists again; not overwriting it")
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    shutil.move(src, dst)
    return {"result": {"moved_back": dst}}


def set_config(ctx: dict, service: str, link: str, target: str) -> dict:
    """Undo of rollback_config: the old link comes back. If the old config was the broken one, the restart fails
    again; that is the state before the action, so it is reported, not treated as a failed undo."""
    _point(Path(ctx["paths"]["shop_etc"]) / link, target, ctx["stamp"] + "u")
    try:
        restart = supervisorctl(ctx, "restart", service)
    except EffectError as exc:
        restart = f"restart did not come up (as before the rollback): {exc}"
    return {"result": {"to": target, "restart": restart}}


EFFECTS = {f.__name__: f for f in (restart_service, pause_process, throttle_process, pause_job, rotate_log,
                                   quarantine_path, rollback_config, slow_noop)}
UNDOS = {f.__name__: f for f in (none, resume_process, unthrottle_process, resume_job, restore_log, restore_path,
                                 set_config)}

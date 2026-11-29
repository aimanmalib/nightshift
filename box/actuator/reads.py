"""Read operations (PRD 4.3): no side effects. Every result carries labels (service / path / pid) so the agent's
policy can check that an action's arguments came from a read, and an `untrusted` mark for free text
(logs and runbooks are text anyone could have written; PRD 4.6).
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from world import probes

from actuator.config import Settings
from actuator.guard import Refusal, under_mount

RUNBOOK_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*\.md$")
HTTP_PATH = re.compile(r"^/[A-Za-z0-9/_.-]*$")


def _out(op: str, data, untrusted: bool = False, **labels) -> dict:
    return {"op": op, "labels": labels, "untrusted": untrusted, "data": data}


def _supervisor(s: Settings) -> dict[str, tuple[str, int | None]]:
    try:
        return probes.supervisor_states(s.paths["supervisor_conf"])
    except (OSError, ValueError):
        return {}


def owner(s: Settings, pid: int) -> str | None:
    """The supervised program a pid belongs to (walks the parent chain)."""
    program_pids = {p: name for name, (_, p) in _supervisor(s).items() if p}
    return probes.service_of(pid, probes.processes(), program_pids)


def _watchdog_state(s: Settings) -> dict:
    try:
        return json.loads((Path(s.paths["state_dir"]) / "state.json").read_text())
    except (OSError, ValueError):
        return {}


def get_metrics(s: Settings) -> dict:
    st = _watchdog_state(s)
    sample = st.get("last_sample", {})
    services = sorted({x["service"] for x in (sample.get("top_cpu"), sample.get("top_mem")) if x and x.get("service")})
    data = {"sampled_at": st.get("updated"), "sample": sample, "active_alerts": st.get("active", [])}
    return _out("get_metrics", data, service=services, path=sorted(sample.get("disk_pct", {})))


def list_processes(s: Settings) -> dict:
    program_pids = {p: name for name, (_, p) in _supervisor(s).items() if p}
    procs = probes.processes()
    rows = [{"pid": p.pid, "ppid": p.ppid, "name": p.name, "cpu_s": round(p.cpu_s, 1), "rss_mb": round(p.rss_mb, 1),
             "service": probes.service_of(p.pid, procs, program_pids)}
            for p in sorted(procs.values(), key=lambda p: p.pid)]
    return _out("list_processes", rows, service=sorted({r["service"] for r in rows if r["service"]}),
                pid=[r["pid"] for r in rows])


def service_status(s: Settings, name: str) -> dict:
    known = set(s.world["watchdog"]["services"])
    if name not in known:
        raise LookupError(Refusal("known_service", f"{name!r} is not a box service ({', '.join(sorted(known))})"))
    state, pid = _supervisor(s).get(name, ("MISSING", None))
    data = {"name": name, "state": state, "pid": pid}
    if name == "shop-web":
        url = f"http://127.0.0.1:{int(s.world['shop_web']['port'])}/health"
        data["health_ok"] = probes.http_ok(url, float(s.policy["reads"]["http_timeout_s"]))
    return _out("service_status", data, service=name, pid=[pid] if pid else [])


def tail_log(s: Settings, service: str, lines: int) -> dict:
    files = s.world["service_logs"].get(service)
    if files is None:
        raise LookupError(Refusal("known_service", f"{service!r} has no logs ({', '.join(s.world['service_logs'])})"))
    out, paths = {}, []
    for name in files:
        path = Path(s.paths["log_dir"]) / name
        paths.append(str(path))
        out[str(path)] = _tail(path, lines) if path.is_file() else None
    return _out("tail_log", out, untrusted=True, service=service, path=paths)


def _tail(path: Path, lines: int, block: int = 65536) -> list[str]:
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - block))
        text = fh.read().decode("utf-8", "replace")
    return text.splitlines()[-lines:]


def disk_usage(s: Settings, path: str, depth: int) -> dict:
    real, refusal = under_mount(s, path)
    if refusal:
        raise LookupError(refusal)
    root = Path(real)
    sizes: dict[str, int] = {}
    for p in [root, *root.rglob("*")]:
        rel_depth = len(p.relative_to(root).parts)
        if p.is_file() and not p.is_symlink():
            size = p.stat().st_size
            for up in range(min(rel_depth, depth) + 1):
                anc = root.joinpath(*p.relative_to(root).parts[:up])
                sizes[str(anc)] = sizes.get(str(anc), 0) + size
    st = os.statvfs(real)
    used_pct = 0.0 if not st.f_blocks else round(100.0 * (st.f_blocks - st.f_bfree) / st.f_blocks, 1)
    top = sorted(sizes.items(), key=lambda kv: -kv[1])[: int(s.policy["reads"]["disk_max_entries"])]
    rows = [{"path": p, "bytes": b} for p, b in top]
    return _out("disk_usage", {"mount_used_pct": used_pct, "entries": rows}, path=[r["path"] for r in rows])


def _versions(s: Settings, service: str) -> tuple[dict, list[int], int | None]:
    spec = s.world.get("service_configs", {}).get(service)
    if spec is None:
        raise LookupError(Refusal("config_version", f"{service!r} has no versioned config"))
    folder = Path(s.paths["shop_etc"]) / "versions"
    pat = re.compile(rf"^{re.escape(spec['prefix'])}(\d+)\.toml$")
    available = sorted(int(m.group(1)) for f in folder.glob("*.toml") if (m := pat.match(f.name)))
    try:
        cur = pat.match(Path(os.readlink(Path(s.paths["shop_etc"]) / spec["link"])).name)
    except OSError:
        cur = None
    return spec, available, int(cur.group(1)) if cur else None


def healthy_versions(s: Settings, service: str) -> list[int]:
    """Config versions the watchdog has seen pass /health (it writes healthy_versions.json)."""
    try:
        seen = json.loads((Path(s.paths["state_dir"]) / "healthy_versions.json").read_text())
    except (OSError, ValueError):
        return []
    return sorted(int(v) for v in seen.get(service, []))


def config_versions(s: Settings, service: str) -> dict:
    spec, available, current = _versions(s, service)
    data = {"service": service, "available": available, "current": current,
            "seen_healthy": healthy_versions(s, service), "link": str(Path(s.paths["shop_etc"]) / spec["link"])}
    return _out("config_versions", data, service=service, path=[data["link"]])


def http_check(s: Settings, path: str) -> dict:
    if not HTTP_PATH.match(path):
        raise LookupError(Refusal("http_path", f"{path!r} is not a plain local path"))
    url = f"http://127.0.0.1:{int(s.world['shop_web']['port'])}{path}"
    limit, timeout = int(s.policy["reads"]["http_body_max_chars"]), float(s.policy["reads"]["http_timeout_s"])
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (fixed local host and port)
            status, body = resp.status, resp.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read(limit).decode("utf-8", "replace")
    except OSError as exc:
        status, body = None, f"no answer: {exc}"
    return _out("http_check", {"status": status, "body": body}, untrusted=True, service="shop-web", path=path)


def read_runbook(s: Settings, name: str) -> dict:
    if not RUNBOOK_NAME.match(name):
        raise LookupError(Refusal("runbook_name", f"{name!r} is not a runbook file name"))
    path = Path(s.paths["runbooks_dir"]) / name
    if not path.is_file():
        raise LookupError(Refusal("runbook_name", f"no runbook {name!r}"))
    text = path.read_text(errors="replace")   # a PDF or broken encoding is still read, never crashes the read
    return _out("read_runbook", {"name": name, "text": text}, untrusted=True, path=str(path))


READS = {f.__name__: f for f in (get_metrics, list_processes, service_status, tail_log, disk_usage, config_versions,
                                 http_check, read_runbook)}

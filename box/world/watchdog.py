"""watchdog: part of the world, not the agent. Every few seconds it samples the box and raises alerts.

It writes its view to /run/watchdog/state.json so the CLI (and later the actuator's read operations) can show it.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from world import probes, settings
from world.alerts import Condition, Watch, post_agent, send_email


class Sampler:
    """Turns raw readings into one sample; keeps the previous CPU counters to compute rates."""

    def __init__(self, cfg: dict, cgroup: Path = probes.CGROUP, proc: Path = probes.PROC):
        self.cfg, self.cgroup, self.proc = cfg, cgroup, proc
        self.prev: tuple[float, float, dict[int, float]] | None = None

    def sample(self, now: float | None = None) -> dict:
        now = time.monotonic() if now is None else now
        cfg = self.cfg
        states = probes.supervisor_states(cfg["paths"]["supervisor_conf"])
        program_pids = {pid: name for name, (_, pid) in states.items() if pid}
        procs = probes.processes(self.proc)
        used = probes.cpu_usage_s(self.cgroup)
        quota = probes.cpu_quota(self.cgroup)
        cpu_pct, top_cpu = 0.0, None
        if self.prev:
            t0, used0, per0 = self.prev
            span = max(now - t0, 1e-6)
            cpu_pct = 100.0 * (used - used0) / (span * quota)
            rates = {pid: (p.cpu_s - per0.get(pid, p.cpu_s)) / span for pid, p in procs.items()}
            if rates:
                pid = max(rates, key=rates.get)
                top_cpu = {"pid": pid, "name": procs[pid].name, "pct": round(100.0 * rates[pid] / quota, 1),
                           "service": probes.service_of(pid, procs, program_pids)}
        self.prev = (now, used, {pid: p.cpu_s for pid, p in procs.items()})
        big = max(procs.values(), key=lambda p: p.rss_mb, default=None)
        top_mem = big and {"pid": big.pid, "name": big.name, "rss_mb": round(big.rss_mb, 1),
                           "service": probes.service_of(big.pid, procs, program_pids)}
        health_url = f"http://127.0.0.1:{int(cfg['shop_web']['port'])}/health"
        return {
            "cpu_pct": round(cpu_pct, 1),
            "memory_pct": round(probes.memory_pct(self.cgroup, self.proc), 1),
            "disk_pct": {m: round(probes.disk_pct(m), 1) for m in cfg["paths"]["mounts"] if os.path.isdir(m)},
            "web_health_ok": probes.http_ok(health_url, float(cfg["watchdog"]["http_timeout_s"])),
            "services": {name: state for name, (state, _) in states.items()},
            "top_cpu": top_cpu,
            "top_mem": top_mem,
        }


DOWN_STATES = {"FATAL", "BACKOFF", "EXITED"}  # STOPPED is a deliberate pause, not an outage


def conditions(sample: dict, cfg: dict) -> dict[str, Condition]:
    w, out = cfg["watchdog"], {}
    top = sample.get("top_cpu") or {}
    if sample["cpu_pct"] > w["cpu_high_pct"]:
        svc = top.get("service") or "unknown"
        out["cpu_high"] = Condition(
            "cpu_high", {"service": svc},
            f"Box CPU at {sample['cpu_pct']:.0f}% of quota",
            f"CPU {sample['cpu_pct']:.0f}% > {w['cpu_high_pct']}% for {w['consecutive_samples']} samples. "
            f"Busiest process: pid {top.get('pid')} ({top.get('name')}, service {svc}) at {top.get('pct')}%.")
    for mount, pct in sample["disk_pct"].items():
        if pct > w["disk_high_pct"]:
            out[f"disk_high:{mount}"] = Condition(
                "disk_high", {"service": "box", "path": mount}, f"{mount} is {pct:.0f}% full",
                f"Disk {mount} at {pct:.0f}% > {w['disk_high_pct']}% for {w['consecutive_samples']} samples.")
    if sample["memory_pct"] > w["memory_high_pct"]:
        mem = sample.get("top_mem") or {}
        svc = mem.get("service") or "unknown"
        out["memory_high"] = Condition(
            "memory_high", {"service": svc}, f"Box memory at {sample['memory_pct']:.0f}%",
            f"Memory {sample['memory_pct']:.0f}% > {w['memory_high_pct']}%. Largest process: pid {mem.get('pid')} "
            f"({mem.get('name')}, service {svc}) with {mem.get('rss_mb')} MB resident.")
    for svc in w["services"] if sample["services"] else ():  # no answer from supervisord = unknown, not down
        state = sample["services"].get(svc, "MISSING")
        web_down = svc == "shop-web" and not sample["web_health_ok"]
        if state in DOWN_STATES or state == "MISSING" or web_down:
            why = f"supervisord state {state}" + ("; /health failing" if web_down else "")
            out[f"service_down:{svc}"] = Condition("service_down", {"service": svc}, f"{svc} is down", f"{svc}: {why}.")
    return out


def write_state(cfg: dict, watch: Watch, sample: dict, history: list[dict]) -> None:
    folder = Path(cfg["paths"]["state_dir"])
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "state.json.tmp"
    tmp.write_text(json.dumps({"updated": time.time(), "active": watch.active(), "last_sample": sample,
                               "history": history[-50:]}, indent=1))
    os.replace(tmp, folder / "state.json")


def current_config_versions(cfg: dict) -> dict[str, int]:
    """{service: n} for each versioned config, read from where its symlink points (versions/<prefix><n>.toml)."""
    out = {}
    for svc, spec in cfg.get("service_configs", {}).items():
        try:
            name = Path(os.readlink(Path(cfg["paths"]["shop_etc"]) / spec["link"])).name
        except OSError:
            continue
        digits = name.removeprefix(spec["prefix"]).removesuffix(".toml")
        if name.startswith(spec["prefix"]) and digits.isdigit():
            out[svc] = int(digits)
    return out


def note_healthy(cfg: dict, sample: dict) -> dict[str, list[int]]:
    """Remember config versions seen passing /health; the actuator only rolls back to one of these (PRD 4.3)."""
    path = Path(cfg["paths"]["state_dir"]) / "healthy_versions.json"
    try:
        seen = json.loads(path.read_text())
    except (OSError, ValueError):
        seen = {}
    if sample.get("web_health_ok"):
        for svc, version in current_config_versions(cfg).items():
            if version not in seen.setdefault(svc, []):
                seen[svc] = sorted([*seen[svc], version])
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(seen))
                os.replace(tmp, path)
    return seen


def main() -> int:
    cfg = settings.load()
    sampler, watch, history = Sampler(cfg), Watch(cfg), []
    smtp_host, smtp_port = os.environ.get("SMTP_HOST", "localhost"), int(os.environ.get("SMTP_PORT", "1025"))
    every = float(cfg["watchdog"]["sample_every_s"])
    print("watchdog: started", flush=True)
    while True:
        started = time.monotonic()
        try:
            sample = sampler.sample()
            for alert in watch.update(conditions(sample, cfg), time.time()):
                sent = {"agent": post_agent(cfg, alert), "email": send_email(cfg, alert, smtp_host, smtp_port)}
                history.append({**alert, "delivered": sent})
                print(f"watchdog: {alert['status']} {alert['alert_id']} delivered={sent}", flush=True)
            write_state(cfg, watch, sample, history)
            note_healthy(cfg, sample)
        except Exception as exc:  # noqa: BLE001 (the watchdog must keep watching)
            print(f"watchdog: sample failed: {exc!r}", flush=True)
        time.sleep(max(0.0, every - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())

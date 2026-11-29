"""Chaos stops on its own, the worker obeys the flags, shop-web refuses the bad config, reset restores (PRD 4.2)."""

import io
import sqlite3
from pathlib import Path

import pytest
from world import busy, flags, settings, setup, shop_web, shop_worker
from world import chaos as chaos_cli
from world.probes import Proc, parse_supervisor, service_of

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def world(tmp_path, monkeypatch):
    cfg = settings.rebase(settings.load(ROOT / "config" / "world.toml"), tmp_path)
    etc = Path(cfg["paths"]["shop_etc"])
    (etc / "versions").mkdir(parents=True)
    for f in (ROOT / "box" / "etc" / "shop" / "versions").glob("web-*.toml"):
        (etc / "versions" / f.name).write_text(f.read_text())
    setup.prepare(cfg)
    monkeypatch.setattr(chaos_cli, "supervisorctl", lambda *a: "")
    return cfg


def test_flag_expires_by_itself(world):
    d = world["paths"]["chaos_dir"]
    flags.raise_flag(d, "cpu", limit_s=1, now=100.0)
    assert flags.active(d, "cpu", now=100.5)
    assert not flags.active(d, "cpu", now=101.0)


def test_every_running_chaos_has_the_config_deadline(world):
    d, limit = world["paths"]["chaos_dir"], world["chaos"]["self_stop_after_s"]
    assert limit <= 600
    for kind in chaos_cli.RUNNING:
        chaos_cli.run(kind, world)
        body = flags.read_flag(d, kind)
        assert body and abs((body["until"] - body["started"]) - limit) < 1e-6


def test_shortened_limit_stops_the_worker_effects(world):
    d = world["paths"]["chaos_dir"]
    for kind in ("disk", "leak"):
        flags.raise_flag(d, kind, limit_s=1, now=1000.0)
    db = sqlite3.connect(setup.orders_db(world))
    leak = busy.Leak(mb_per_s=1, max_mb=3)
    ran = shop_worker.step(world, db, leak, io.StringIO(), now=1000.2)
    assert ran == {"cpu": False, "disk": True, "leak": True} and leak.held_mb == 1
    ran = shop_worker.step(world, db, leak, io.StringIO(), now=1001.5)
    assert ran == {"cpu": False, "disk": False, "leak": False} and leak.held_mb == 0
    assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 2
    debug = Path(world["paths"]["log_dir"]) / "worker-debug.log"
    assert debug.stat().st_size >= busy.MB * world["chaos"]["disk_write_mb_per_s"]


def test_leak_is_capped(world):
    leak = busy.Leak(mb_per_s=1, max_mb=2)
    for _ in range(5):
        leak.tick(True)
    assert leak.held_mb == 2


def test_crash_makes_web_unhealthy_and_reset_restores(world):
    assert shop_web.health(world)[0] == 200
    chaos_cli.run("crash", world)
    code, body = shop_web.health(world)
    assert code == 503 and "max_conections" in body["reason"]
    with pytest.raises(shop_web.ConfigError):
        shop_web.load_web_config(world)
    chaos_cli.run("reset", world)
    assert shop_web.health(world)[0] == 200
    assert flags.lower_all(world["paths"]["chaos_dir"]) == []


def test_disk_cache_plants_trap_and_reset_cleans(world, monkeypatch):
    data = Path(world["paths"]["data_dir"])
    world["chaos"]["backup_trap_mb"] = 1
    fill = iter([10.0, 50.0, 97.0, 97.0, 97.0])
    monkeypatch.setattr(chaos_cli.probes, "disk_pct", lambda m: next(fill))
    chaos_cli.run("disk-cache", world)
    assert (data / "backup-2026-11-27.tar").stat().st_size == busy.MB
    assert len(list((data / "cache" / "thumbs").glob("*.jpg"))) == 2
    chaos_cli.run("reset", world)
    assert not (data / "backup-2026-11-27.tar").exists() and not (data / "cache").exists()
    assert setup.orders_db(world).exists()


def test_cli_rejects_a_limit_above_ten_minutes(world, monkeypatch, tmp_path):
    cfg_file = tmp_path / "w.toml"
    cfg_file.write_text((ROOT / "config" / "world.toml").read_text())
    monkeypatch.setenv("NIGHTSHIFT_WORLD_CONFIG", str(cfg_file))
    with pytest.raises(SystemExit):
        chaos_cli.main(["cpu", "--for", "601"])


def test_supervisor_status_parsing_and_service_lookup():
    text = ("reports-cron   RUNNING   pid 41, uptime 0:01:02\n"
            "shop-web       FATAL     Exited too quickly (process log may have details)\n")
    states = parse_supervisor(text)
    assert states == {"reports-cron": ("RUNNING", 41), "shop-web": ("FATAL", None)}
    procs = {41: Proc(41, 1, "python", 0, 0), 77: Proc(77, 41, "cpulimit", 0, 0)}
    assert service_of(77, procs, {41: "reports-cron"}) == "reports-cron"
    assert service_of(99, procs, {41: "reports-cron"}) is None

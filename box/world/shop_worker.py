"""shop-worker: writes an order to SQLite every second and logs it. Chaos hooks are flag files in /run/chaos."""

from __future__ import annotations

import random
import sqlite3
import sys
import time
from pathlib import Path

from world import busy, flags, settings
from world.setup import SCHEMA, orders_db

ITEMS = ("tea", "coffee", "bread", "rice", "noodles", "kaya toast")


def step(cfg: dict, db: sqlite3.Connection, leak: busy.Leak, log, now: float | None = None) -> dict:
    """One worker tick. Returns which chaos effects ran (for tests and the log)."""
    chaos_dir, c = cfg["paths"]["chaos_dir"], cfg["chaos"]
    ran = {"cpu": False, "disk": False, "leak": False}
    item = random.choice(ITEMS)  # noqa: S311 (demo data, not security)
    db.execute("INSERT INTO orders (created, item) VALUES (?, ?)", (time.time(), item))
    db.commit()
    log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} order ok item={item}\n")
    log.flush()
    if flags.active(chaos_dir, "cpu", now):
        busy.spin(float(cfg["shop_worker"]["order_every_s"]))
        ran["cpu"] = True
    if flags.active(chaos_dir, "disk", now):
        busy.flood(Path(cfg["paths"]["log_dir"]) / "worker-debug.log", float(c["disk_write_mb_per_s"]))
        ran["disk"] = True
    live_leak = flags.active(chaos_dir, "leak", now)
    leak.tick(live_leak)
    ran["leak"] = live_leak
    return ran


def main() -> int:
    cfg = settings.load()
    period = float(cfg["shop_worker"]["order_every_s"])
    leak = busy.Leak(float(cfg["chaos"]["leak_mb_per_s"]), float(cfg["chaos"]["leak_max_mb"]))
    db = sqlite3.connect(orders_db(cfg))
    db.execute(SCHEMA)
    log_path = Path(cfg["paths"]["log_dir"]) / "worker.log"
    print("shop-worker: started", flush=True)
    while True:
        started = time.monotonic()
        try:
            with open(log_path, "a") as log:
                ran = step(cfg, db, leak, log)
        except (OSError, sqlite3.Error) as exc:  # a full disk must not kill the worker
            print(f"shop-worker: tick failed: {exc}", flush=True)
            ran = {}
        if not ran.get("cpu"):
            time.sleep(max(0.0, period - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())

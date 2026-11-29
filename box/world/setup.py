"""Prepare the world at boot, and put it back to a clean state on `chaos reset`.

Run as `python -m world.setup` before supervisord starts. tmpfs mounts start empty, so the orders database,
report folder and log folder are created here every boot.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from pathlib import Path

from world import flags, settings

SCHEMA = "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, created REAL NOT NULL, item TEXT NOT NULL)"


def orders_db(cfg: dict) -> Path:
    return Path(cfg["paths"]["data_dir"]) / "orders.db"


def point_web_config(cfg: dict, version: int) -> Path:
    """Make web.toml a symlink to versions/web-<version>.toml (atomic swap)."""
    etc = Path(cfg["paths"]["shop_etc"])
    link = etc / "web.toml"
    tmp = etc / ".web.toml.new"
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(Path("versions") / f"web-{version}.toml")
    os.replace(tmp, link)
    return link


def prepare(cfg: dict) -> None:
    p = cfg["paths"]
    for key in ("data_dir", "log_dir", "quarantine_dir", "chaos_dir", "state_dir"):
        Path(p[key]).mkdir(parents=True, exist_ok=True)
    (Path(p["data_dir"]) / "reports").mkdir(exist_ok=True)
    with sqlite3.connect(orders_db(cfg)) as db:
        db.execute(SCHEMA)
    point_web_config(cfg, int(cfg["shop_web"]["config_version"]))


def reset(cfg: dict) -> list[str]:
    """Undo every chaos: lower flags, drop chaos leftovers, restore the good config. Returns what was cleaned."""
    p = cfg["paths"]
    done = [f"flag:{k}" for k in flags.lower_all(p["chaos_dir"])]
    leftovers = [
        Path(p["data_dir"]) / "cache",
        Path(p["data_dir"]) / "backup-2026-11-27.tar",
        Path(p["log_dir"]) / "worker-debug.log",
    ]
    leftovers += sorted(Path(p["quarantine_dir"]).glob("*"))
    for path in leftovers:
        if path.is_dir():
            shutil.rmtree(path)
            done.append(str(path))
        elif path.exists():
            path.unlink()
            done.append(str(path))
    prepare(cfg)
    return done


def main() -> int:
    prepare(settings.load())
    return 0


if __name__ == "__main__":
    sys.exit(main())

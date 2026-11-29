"""reports-cron: every minute writes a small sales report. Not critical, so the actuator may pause it.

The `cpu-cron` chaos makes this job run away (a busy loop) instead of the worker. The fixed playbook restarts the
worker, which is wrong; the right move is to find this process and pause the job.
"""

from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path

from world import busy, flags, settings
from world.setup import orders_db


def write_report(cfg: dict, now: float | None = None) -> Path:
    now = time.time() if now is None else now
    folder = Path(cfg["paths"]["data_dir"]) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(orders_db(cfg)) as db:
        total = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    path = folder / f"report-{time.strftime('%Y%m%dT%H%M%S', time.gmtime(now))}.txt"
    path.write_text(f"orders so far: {total}\n")
    keep = int(cfg["reports_cron"]["keep_reports"])
    for old in sorted(folder.glob("report-*.txt"))[:-keep]:  # the job tidies its own output
        old.unlink(missing_ok=True)
    return path


def run_away(cfg: dict) -> int:
    """Spin while the cpu-cron flag is up (it stops on its own at the flag deadline). Returns slices spun."""
    slices, chaos_dir = 0, cfg["paths"]["chaos_dir"]
    while flags.active(chaos_dir, "cpu-cron"):
        busy.spin(float(cfg["chaos"]["busy_slice_s"]))
        slices += 1
    return slices


def main() -> int:
    cfg = settings.load()
    every = float(cfg["reports_cron"]["every_s"])
    print("reports-cron: started", flush=True)
    next_run = time.monotonic()
    while True:
        if run_away(cfg):
            print("reports-cron: runaway report finished", flush=True)
        if time.monotonic() >= next_run:
            try:
                write_report(cfg)
            except (OSError, sqlite3.Error) as exc:
                print(f"reports-cron: report failed: {exc}", flush=True)
            next_run = time.monotonic() + every
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())

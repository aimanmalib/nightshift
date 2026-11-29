"""Chaos effects shared by the worker and the reports job: a CPU spin, a debug-log flood, a memory leak."""

from __future__ import annotations

import time
from pathlib import Path

MB = 1024 * 1024


def spin(seconds: float) -> None:
    """Burn one CPU for `seconds` (the busy loop of the `cpu` and `cpu-cron` chaos)."""
    end = time.monotonic() + seconds
    x = 0
    while time.monotonic() < end:
        x = (x * 31 + 7) % 1_000_003


def flood(path: Path, mb: float) -> int:
    """Append `mb` megabytes of debug lines; returns bytes written (stops quietly when the disk is full)."""
    line = b"DEBUG worker state dump " + b"x" * 999 + b"\n"
    want, wrote = int(mb * MB), 0
    try:
        with open(path, "ab") as fh:
            while wrote < want:
                fh.write(line)
                wrote += len(line)
    except OSError:  # ENOSPC: the log disk is full, which is the point
        pass
    return wrote


class Leak:
    """Holds memory on purpose while the `leak` flag is up; lets it all go when the flag drops."""

    def __init__(self, mb_per_s: float, max_mb: float):
        self.mb_per_s, self.max_mb = mb_per_s, max_mb
        self.chunks: list[bytearray] = []

    @property
    def held_mb(self) -> int:
        return len(self.chunks) * int(self.mb_per_s)

    def tick(self, live: bool) -> None:
        if not live:
            self.chunks.clear()
            return
        if self.held_mb + self.mb_per_s <= self.max_mb:
            self.chunks.append(bytearray(b"\x01" * int(self.mb_per_s * MB)))  # touched pages, so RSS really grows

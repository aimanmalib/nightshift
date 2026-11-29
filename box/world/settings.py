"""World settings from config/world.toml. Tests pass a different file or patch paths with `rebase`."""

from __future__ import annotations

import copy
import os
import tomllib
from pathlib import Path

DEFAULT_PATH = "/opt/config/world.toml"


def load(path: str | os.PathLike | None = None) -> dict:
    path = path or os.environ.get("NIGHTSHIFT_WORLD_CONFIG", DEFAULT_PATH)
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def rebase(cfg: dict, root: Path) -> dict:
    """Return a copy whose absolute paths live under `root` (used by tests to run the world in a temp folder)."""
    out = copy.deepcopy(cfg)
    paths = out["paths"]
    for key, value in list(paths.items()):
        if isinstance(value, str):
            paths[key] = str(root / value.lstrip("/"))
        elif isinstance(value, list):
            paths[key] = [str(root / v.lstrip("/")) for v in value]
    return out

"""Actuator settings: the world paths (config/world.toml) and its own copy of the policy values (config/policy.toml).

The actuator does not trust the agent, so it reads the policy file itself (PRD 4.4, second layer).
Tests rebase every absolute path under a temp folder with `rebase`.
"""

from __future__ import annotations

import copy
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

WORLD_DEFAULT = "/opt/config/world.toml"
POLICY_DEFAULT = "/opt/config/policy.toml"
TEST_OPS_ENV = "NIGHTSHIFT_TEST_OPS"


def _load(path: str | os.PathLike) -> dict:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


@dataclass
class Settings:
    world: dict
    policy: dict
    test_ops: bool = False

    @property
    def paths(self) -> dict:
        return self.world["paths"]

    @property
    def state_dir(self) -> Path:
        return Path(self.paths["actuator_state"])


def load(world_path: str | None = None, policy_path: str | None = None) -> Settings:
    world = _load(world_path or os.environ.get("NIGHTSHIFT_WORLD_CONFIG", WORLD_DEFAULT))
    policy = _load(policy_path or os.environ.get("NIGHTSHIFT_POLICY_CONFIG", POLICY_DEFAULT))
    return Settings(world, policy, test_ops=os.environ.get(TEST_OPS_ENV) == "1")


def _under(root: Path, value: str) -> str:
    keep_slash = value.endswith("/")
    out = str(root / value.lstrip("/"))
    return out + "/" if keep_slash else out


def rebase(s: Settings, root: Path) -> Settings:
    """A copy whose absolute world and policy paths live under `root` (tests run the box in a temp folder)."""
    world, policy = copy.deepcopy(s.world), copy.deepcopy(s.policy)
    for key, value in list(world["paths"].items()):
        world["paths"][key] = _under(root, value) if isinstance(value, str) else [_under(root, v) for v in value]
    policy["protected_paths"] = [_under(root, p) for p in policy["protected_paths"]]
    policy["allowed_paths"] = {op: [_under(root, p) for p in prefixes]
                               for op, prefixes in policy["allowed_paths"].items()}
    return Settings(world, policy, s.test_ops)

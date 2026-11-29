"""Load and validate config/*.toml. Values live in config files; code only reads them."""

from __future__ import annotations

import tomllib
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModelPrice(_Strict):
    input: float = Field(ge=0)
    cache_write_5m: float = Field(ge=0)
    cache_write_1h: float = Field(ge=0)
    cache_read: float = Field(ge=0)
    output: float = Field(ge=0)


class Prices(_Strict):
    source: str
    read_on: date
    models: dict[str, ModelPrice]

    def cost_usd(
        self,
        model: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_read_tokens: int = 0,
        cache_write_5m_tokens: int = 0,
        cache_write_1h_tokens: int = 0,
    ) -> float:
        """Cost of one API call in USD. Unknown model = KeyError (never guess a price)."""
        p = self.models[model]
        total = (
            input_tokens * p.input
            + output_tokens * p.output
            + cache_read_tokens * p.cache_read
            + cache_write_5m_tokens * p.cache_write_5m
            + cache_write_1h_tokens * p.cache_write_1h
        )
        return total / 1_000_000


def read_toml(name: str, config_dir: Path | None = None) -> dict:
    path = (config_dir or CONFIG_DIR) / f"{name}.toml"
    with path.open("rb") as fh:
        return tomllib.load(fh)


def load_prices(config_dir: Path | None = None) -> Prices:
    return Prices.model_validate(read_toml("prices", config_dir))

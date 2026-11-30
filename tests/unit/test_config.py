"""Config files parse, and the cost maths matches the price table (shape-based, no owner data pinned)."""

import pytest

from nightshift_agent.config import Prices, load_prices, read_toml

REQUIRED = ["agent", "policy", "world", "prices"]


@pytest.mark.parametrize("name", REQUIRED)
def test_config_files_parse(name):
    assert isinstance(read_toml(name), dict)


def test_prices_cover_the_models_the_agent_can_use():
    prices = load_prices()
    agent = read_toml("agent")
    assert agent["llm"]["model"] in prices.models


def test_cost_is_linear_in_tokens():
    prices = Prices.model_validate(
        {
            "source": "fixture",
            "read_on": "2026-01-01",
            "models": {
                "m": {"input": 2.0, "cache_write_5m": 2.5, "cache_write_1h": 4.0, "cache_read": 0.1, "output": 10.0}
            },
        }
    )
    assert prices.cost_usd("m", input_tokens=1_000_000) == pytest.approx(2.0)
    assert prices.cost_usd(
        "m", input_tokens=500_000, output_tokens=100_000, cache_read_tokens=1_000_000
    ) == pytest.approx(1.0 + 1.0 + 0.1)


def test_unknown_model_has_no_price():
    with pytest.raises(KeyError):
        load_prices().cost_usd("not-a-model", input_tokens=1)


def test_policy_has_every_rule_input():
    policy = read_toml("policy")
    assert policy["managed_services"]
    assert policy["protected_paths"]
    assert set(policy["verify"]) == {"cpu_high", "disk_high", "service_down", "memory_high"}
    lim = policy["limits"]
    assert lim["throttle_pct_min"] < lim["throttle_pct_max"]


def test_the_agent_waits_longer_for_the_actuator_than_an_action_may_run():
    """Red team, 30 Nov: the agent gave up after 30 s while an action could run for 120 s, so a slow action could be
    reported failed (and undone or escalated) while it was still running in the box."""
    assert read_toml("agent")["actuator"]["timeout_s"] > read_toml("policy")["ops"]["timeout_s"]


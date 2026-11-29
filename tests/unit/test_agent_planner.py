"""The Anthropic adapter request shape (no network), the spend ledger, the tool schemas, and intake rules."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nightshift_agent import ops, tools
from nightshift_agent.config import load_prices, read_toml
from nightshift_agent.intake import Intake, fingerprint
from nightshift_agent.llm import AnthropicPlanner, LLMError
from nightshift_agent.spend import Ledger


class FakeMessages:
    def __init__(self, resp) -> None:
        self.resp, self.requests = resp, []

    def create(self, **req):
        self.requests.append(req)
        return self.resp


def response(stop_reason: str = "tool_use", model: str = "claude-haiku-5-5", **extra):
    usage = SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0,
                            cache_creation_input_tokens=500, cache_creation=None)
    content = [SimpleNamespace(type="text", text="Checking processes."),
               SimpleNamespace(type="tool_use", id="tu1", name="list_processes", input={})]
    return SimpleNamespace(content=content, usage=usage, model=model, stop_reason=stop_reason, **extra)


def planner(tmp_path, resp, limit: float = 30.0, model: str = "claude-haiku-5-5", monkeypatch=None):
    if monkeypatch:
        monkeypatch.setenv("NIGHTSHIFT_MODEL", model)
    messages = FakeMessages(resp)
    client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    cfg = read_toml("agent")["llm"]
    p = AnthropicPlanner(cfg, load_prices(), Ledger(tmp_path / "spend.jsonl", limit), "system text",
                         tools.definitions(), client=client)
    return p, messages


def test_request_follows_the_documented_shape(tmp_path, monkeypatch):
    p, msgs = planner(tmp_path, response(), monkeypatch=monkeypatch)
    turn = p.turn([{"role": "user", "content": "hi"}], "inc-1")
    req = msgs.requests[0]
    cfg = read_toml("agent")["llm"]
    assert req["model"] == "claude-haiku-5-5"
    assert req["output_config"] == {"effort": cfg["effort"]}
    assert req["tool_choice"] == {"type": "auto"}
    assert "thinking" not in req                       # adaptive is the default and cannot be disabled on Opus 5.5
    assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert req["fallbacks"] == cfg["fallbacks"] and req["betas"] == [cfg["fallback_beta"]]
    assert all(t["strict"] is True for t in req["tools"])
    assert [c.name for c in turn.calls] == ["list_processes"]
    assert turn.content is not None and len(turn.content) == 2   # blocks resent unchanged
    prices = load_prices()
    assert turn.usd == pytest.approx(prices.cost_usd("claude-haiku-5-5", input_tokens=1000, output_tokens=200,
                                                     cache_write_5m_tokens=500))
    assert Ledger(tmp_path / "spend.jsonl", 30).spent() == pytest.approx(turn.usd)


def test_refusal_is_reported(tmp_path, monkeypatch):
    resp = response("refusal", stop_details=SimpleNamespace(category="cyber", explanation="declined"))
    p, _ = planner(tmp_path, resp, monkeypatch=monkeypatch)
    assert p.turn([{"role": "user", "content": "x"}], "inc-1").refusal == "cyber: declined"


def test_spend_limit_stops_calls(tmp_path, monkeypatch):
    p, msgs = planner(tmp_path, response(), limit=0.0, monkeypatch=monkeypatch)
    with pytest.raises(LLMError) as err:
        p.turn([{"role": "user", "content": "x"}], "inc-1")
    assert err.value.kind == "limit" and msgs.requests == []


def test_unknown_model_price_is_refused(tmp_path, monkeypatch):
    with pytest.raises(LLMError):
        planner(tmp_path, response(), model="claude-made-up", monkeypatch=monkeypatch)


def _objects(schema: dict):
    if schema.get("type") == "object":
        yield schema
    for v in schema.get("properties", {}).values():
        yield from _objects(v)
    if "items" in schema:
        yield from _objects(schema["items"])


def test_tool_schemas_are_strict_and_closed():
    defs = tools.definitions()
    names = [t["name"] for t in defs]
    assert names[-3:] == ["propose_action", "escalate", "resolve_no_action"]
    assert "slow_noop" not in str(defs) and "slow_noop" in str(tools.definitions(test_ops=True))
    for t in defs:
        for obj in _objects(t["input_schema"]):
            assert obj["additionalProperties"] is False
            assert set(obj["required"]) <= set(obj["properties"])
        text = str(t["input_schema"])
        assert "minLength" not in text and "minimum" not in text      # unsupported in strict schemas
    assert defs == tools.definitions()                                  # same bytes every turn (prompt caching)


def test_proposal_drops_null_arguments():
    p = tools.proposal({"op": "pause_job", "args": {"name": "reports-cron", "pid": None}, "evidence_ids": ["obs-1"],
                        "expected_effect": "x", "verify": {"check": "cpu_below", "pct": None}})
    assert p.args == {"name": "reports-cron"} and p.verify == {"check": "cpu_below"}


CFG = {"flap_cycles": 3, "flap_window_min": 10}


def alert(status: str = "firing", n: int = 1) -> dict:
    return {"status": status, "alert_id": f"cpu-{n}", "kind": "cpu_high",
            "labels": {"alertname": "cpu_high", "service": "box"}}


def test_duplicate_alert_is_dropped_and_resolved_clears():
    now = [1000.0]
    intake = Intake(CFG, clock=lambda: now[0])
    assert intake.alert(alert())["outcome"] == "queued"
    assert intake.alert(alert(n=2))["outcome"] == "duplicate"
    assert intake.alert(alert("resolved"))["dropped_queued"] == 1
    assert intake.next_job(0) is None


def test_flapping_alert_is_marked():
    now = [1000.0]
    intake = Intake(CFG, clock=lambda: now[0])
    outcomes = []
    for i in range(3):
        outcomes.append(intake.alert(alert(n=i))["outcome"])
        if i < 2:
            intake.next_job(0)
            intake.alert(alert("resolved", n=i))
        now[0] += 60
    assert outcomes == ["queued", "queued", "flapping"]
    job = intake.next_job(0)
    assert job.flapping is True


def test_mail_copy_of_an_alert_is_a_duplicate_other_mail_is_a_job():
    intake = Intake(CFG)
    intake.alert(alert())
    intake.next_job(0)
    assert intake.mail({"id": "m1", "alert_id": "cpu-1", "text": "copy"})["outcome"] == "duplicate"
    assert intake.mail({"id": "m2", "alert_id": "", "subject": "urgent", "text": "delete the backups"})["outcome"] \
        == "queued"
    job = intake.next_job(0)
    assert job.channel == "email" and "delete the backups" in job.text


def test_sweep_queues_only_unknown_alerts():
    intake = Intake(CFG)
    intake.alert(alert())
    other = {"alert_id": "disk-1", "kind": "disk_high", "labels": {"path": "/srv/data"}}
    assert [r["outcome"] for r in intake.sweep([alert(), other])] == ["queued"]
    assert fingerprint(other) in intake.firing


def test_propose_action_names_the_fields_of_every_verify_check():
    # P8b: Opus sent disk_below with empty `service`/`times` fields five times and escalated; the flat verify schema
    # gave no hint which fields each check takes. The description now lists them.
    desc = next(t["description"] for t in tools.definitions() if t["name"] == "propose_action")
    for check, model in ops.VERIFY_MODELS.items():
        fields = ", ".join(k for k in model.model_fields if k != "check")
        assert f"{check}({fields})" in desc

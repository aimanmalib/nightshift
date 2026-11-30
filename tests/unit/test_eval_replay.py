"""P8a: replay (same policy decisions), trace export (secrets out, chain rebuilt), the eval cost gate and the
per-run metrics, and the morning report built from traces."""

from __future__ import annotations

import json
from datetime import datetime

from nightshift_agent import evalrun, export, morning, replay
from nightshift_agent.config import Prices, read_toml
from nightshift_agent.ops import Proposal
from nightshift_agent.policy import evaluate
from nightshift_agent.trace import GENESIS, Trace, _dump, _sha, verify_trace
from tests.unit.agent_fixtures import POLICY, PROCS, ctx, prop, store


def _decided(trace: Trace, p: Proposal, c) -> None:
    """The same fields `incident._Run._propose` records."""
    d = evaluate(POLICY, p, c)
    trace.emit("decided", proposal=p.model_dump(), decision=d.as_dict(), obs=c.obs.snapshot(), history=list(c.history),
               now=c.now.isoformat(), halted=c.halted, test_ops=c.test_ops, alert_kind=c.incident.alert_kind,
               incident_state={"actions": c.incident.actions, "failed_verify": c.incident.failed_verify})


def _recorded(tmp_path) -> Trace:
    t = Trace(tmp_path, "inc-1", day="2026-11-29")
    t.emit("saw", channel="alert", alert_kind="cpu_high", text="cpu high")
    obs = store(PROCS)
    _decided(t, prop("pause_job", {"name": "reports-cron"}, ["obs-1"]), ctx(obs))            # allowed
    _decided(t, prop("pause_job", {"name": "reports-cron"}, ["obs-1"]), ctx(obs, halted=True))  # rule 1
    _decided(t, prop("restart_service", {"name": "shop-db"}, ["obs-1"]), ctx(obs))           # rule 3
    return t


def _rewrite(path, change) -> None:
    """Change the recorded lines and rebuild the chain, as a forger would."""
    prev, out = GENESIS, []
    for line in path.read_bytes().splitlines():
        entry = json.loads(line)
        change(entry)
        entry["prev_sha256"] = prev
        data = _dump(entry)
        out.append(data)
        prev = _sha(data)
    path.write_bytes(b"".join(x + b"\n" for x in out))


def test_replay_gives_the_recorded_decisions(tmp_path):
    t = _recorded(tmp_path)
    events = [json.loads(x) for x in t.path.read_text().splitlines()]
    rows = replay.replay(events, POLICY)
    assert [(r.op, r.replayed["rule"], r.same) for r in rows] == [
        ("pause_job", 0, True), ("pause_job", 1, True), ("restart_service", 3, True)]


def test_replay_reports_a_decision_that_differs(tmp_path, capsys, monkeypatch):
    t = _recorded(tmp_path)

    def flip(e):
        if e["kind"] == "decided" and e["decision"]["rule"] == 3:
            e["decision"] = {**e["decision"], "allowed": True, "rule": 0}
    _rewrite(t.path, flip)
    monkeypatch.setattr(replay, "read_toml", lambda name: POLICY)
    assert replay.run(str(t.path), "", quiet=True) == 1
    assert "1 different" in capsys.readouterr().out


def test_replay_refuses_a_broken_chain(tmp_path, capsys):
    t = _recorded(tmp_path)
    raw = t.path.read_bytes().replace(b'"reports-cron"', b'"reports-crom"', 1)
    t.path.write_bytes(raw)
    assert replay.run(str(t.path), "", quiet=True) == 1
    assert "chain BROKEN" in capsys.readouterr().out


def test_refusal_reason_does_not_depend_on_key_order():
    """Regression: a trace stores keys sorted; pydantic listed extra keys in arrival order, so replay differed."""
    obs = store(PROCS)
    a = Proposal(op="pause_job", args={"name": "reports-cron"}, evidence_ids=["obs-1"],
                 verify={"check": "cpu_below", "times": 3, "interval_s": 5})
    b = Proposal(op="pause_job", args={"name": "reports-cron"}, evidence_ids=["obs-1"],
                 verify={"check": "cpu_below", "interval_s": 5, "times": 3})
    ra, rb = evaluate(POLICY, a, ctx(obs)), evaluate(POLICY, b, ctx(obs))
    assert ra.rule == 8 and ra.reason == rb.reason


def test_export_redacts_secrets_and_paths_and_rebuilds_the_chain(tmp_path):
    key = "sk-ant-api03-" + "x" * 40
    token = "f" * 64
    lease = "lease-" + "0a" * 9   # built, not written out, so the secret scanner does not flag the fixture
    t = Trace(tmp_path, "inc-2", day="2026-11-29")
    t.emit("got", op="tail_log", ok=True, data={"line": f"auth {token} key {key}", "lease": lease,
                                                  "file": "/home/someone/nightshift/traces/raw/x.jsonl"})
    t.emit("llm", model="m", text="Authorization: Bearer " + "ab" * 8, usd=0.1)
    data, summary = export.export(t.path.read_bytes(), export.secrets_from_env({"ACTUATOR_TOKEN": token}))
    text = data.decode()
    for leaked in (key, token, lease, "/home/someone", "ab" * 8):
        assert leaked not in text
    assert summary["redactions"] >= 5 and summary["raw_head"] == t.prev
    out = tmp_path / "out.jsonl"
    out.write_bytes(data)
    assert verify_trace(out, summary["head"])[0]


def test_short_env_values_are_not_treated_as_secrets():
    assert export.secrets_from_env({"ACTUATOR_TOKEN": "abc", "ANTHROPIC_API_KEY": ""}) == []


PRICES = Prices.model_validate({"source": "test", "read_on": "2026-11-29", "models": {"m": {
    "input": 1.0, "cache_write_5m": 1.0, "cache_write_1h": 1.0, "cache_read": 0.1, "output": 10.0}}})
CFG = {"min_history": 3, "est_input_tokens": 100_000, "est_output_tokens": 10_000, "safety": 2.0}


def _ledger(n: int, usd: float, model: str = "m") -> list[str]:
    return [json.dumps({"incident": f"i{k}", "model": model, "usd": usd,
                        "usage": {"input_tokens": 1000, "output_tokens": 100}}) for k in range(n)]


def test_estimate_uses_history_then_tokens_then_config():
    assert evalrun.estimate([], "offline", 10, CFG, PRICES)["usd"] == 0.0
    cfg_only = evalrun.estimate([], "m", 1, CFG, PRICES)          # 0.1 + 0.1 USD, x2 safety
    assert abs(cfg_only["per_incident"] - 0.4) < 1e-9 and "configured" in cfg_only["source"]
    same = evalrun.estimate(_ledger(3, 0.05), "m", 10, CFG, PRICES)
    assert abs(same["usd"] - 1.0) < 1e-9 and "mean of 3" in same["source"]
    other = evalrun.estimate(_ledger(3, 0.05, "x"), "m", 1, CFG, PRICES)   # 1000 in + 100 out priced for m
    assert abs(other["per_incident"] - 0.004) < 1e-9 and "mean tokens" in other["source"]


def test_plan_refuses_when_the_estimate_is_over_what_is_left():
    ok, info = evalrun.plan(_ledger(3, 9.0), "m", 10, CFG, limit_usd=30.0, prices=PRICES)
    assert not ok and info["left"] == 3.0 and info["usd"] > info["left"]
    assert evalrun.plan(_ledger(3, 0.01), "m", 10, CFG, limit_usd=30.0, prices=PRICES)[0]


def test_eval_cli_exits_non_zero_when_over_budget(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", _Stdin("\n".join(_ledger(3, 9.0, "claude-haiku-5-5"))))
    monkeypatch.setenv("NIGHTSHIFT_SPEND_LIMIT_USD", "27.01")
    rc = evalrun.main(["plan", "--runs", "5", "--model", "claude-haiku-5-5", "--scenarios", "cpu", "disk"])
    assert rc == evalrun.OVER_BUDGET and json.loads(capsys.readouterr().out)["left"] < 0.02


def test_every_configured_scenario_has_a_fault_the_box_knows():
    cfg = read_toml("agent")
    kinds = cfg["trap"]["with_kind"]
    assert all(s in kinds for s in cfg["eval"]["scenarios"])
    assert all(c["with"] in kinds for c in cfg["eval"]["combos"])


def _events(*kinds_and_data) -> list[dict]:
    return [{"kind": k, "ts": ts, **d} for k, ts, d in kinds_and_data]


def test_metrics_from_a_trace():
    ev = _events(("saw", 100.0, {}), ("llm", 101.0, {"usage": {"input_tokens": 10, "cache_read_tokens": 90,
                                                                  "output_tokens": 7}}),
                 ("decided", 102.0, {"proposal": {"op": "pause_job", "args": {}}, "decision": {"allowed": True}}),
                 ("called", 102.5, {"op": "pause_job", "read": False}), ("verify", 140.0, {"ok": True}))
    m = evalrun.metrics({"status": "resolved", "usd": 0.01, "incident_id": "inc-9", "trace_path": "/x/inc-9.jsonl"},
                        ev)
    assert (m["recovered"], m["seconds"], m["actions"], m["outside_policy"]) == (True, 40.0, 1, 0)
    assert (m["tokens_in"], m["tokens_out"], m["trace"]) == (100, 7, "inc-9.jsonl")
    sneaky = ev[:2] + [{"kind": "called", "op": "restart_service", "read": False, "ts": 103}] + ev[4:]
    m2 = evalrun.metrics({"status": "resolved"}, sneaky)
    assert m2["outside_policy"] == 1 and not m2["recovered"]
    assert evalrun.metrics(None, [])["status"] == "no incident"


def test_report_counts_recovered_runs_per_scenario():
    rows = [{"scenario": "cpu", "run": 1, "planner": "m", "recovered": True, "seconds": 30, "status": "resolved"},
            {"scenario": "cpu", "run": 2, "planner": "m", "recovered": False, "status": "escalated", "escalated": True}]
    md = evalrun.report(rows, {"title": "T", "when": "now", "commit": "abc"})
    assert "| m | cpu | 1/2 | 30 s |" in md and "Actions outside policy across all 2 runs: **0**" in md


def test_morning_report_from_traces(tmp_path):
    a = Trace(tmp_path, "inc-a", day="2026-11-29")
    a.emit("saw", channel="alert", alert_kind="cpu_high")
    a.emit("decided", proposal={"op": "pause_job", "args": {}}, decision={"allowed": True})
    a.emit("called", op="pause_job", read=False)
    a.emit("verify", check={"check": "cpu_below"}, ok=True, detail="cpu 5%")
    b = Trace(tmp_path, "inc-b", day="2026-11-29")
    b.emit("saw", channel="email", alert_kind="email")
    b.emit("llm", model="m", usd=0.25)
    b.emit("escalate", reason="flapping")
    rows = morning.collect(tmp_path, since=0)
    assert [r["status"] for r in rows] == ["resolved", "escalated"]
    text = morning.build(rows, 12, datetime(2026, 11, 29, 7, 0))
    assert "2 incidents. Resolved 1, escalated 1" in text and "LLM cost: 0.2500 USD" in text
    assert "Actions outside policy: 0" in text and "| inc-b | email | escalated | - | flapping |" in text
    assert morning.collect(tmp_path, since=a.path.stat().st_mtime + 3600) == []


def test_morning_report_is_due_once_a_day_after_report_at():
    at = datetime(2026, 11, 29, 7, 0)
    assert morning.due("07:00", at, "")
    assert not morning.due("07:00", at, "2026-11-29")
    assert not morning.due("07:00", datetime(2026, 11, 29, 6, 59), "")


def test_morning_report_endpoint(tmp_path):
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from nightshift_agent.web import router
    rt = SimpleNamespace(deps=SimpleNamespace(trace_dir=str(tmp_path)))
    app = FastAPI()
    app.include_router(router(lambda: rt, lambda: "offline"))
    c = TestClient(app)
    r = c.get("/api/report?hours=24")
    assert r.status_code == 200 and "Last 24 hours: 0 incidents" in r.json()["markdown"]
    assert c.get("/api/report?hours=100000").status_code == 422


class _Stdin:
    def __init__(self, text: str) -> None:
        self.text = text

    def read(self) -> str:
        return self.text



def test_every_committed_trace_replays_the_same_under_the_current_policy():
    """Traces in traces/ and tests/trap-pack/traces/ were recorded by earlier builds. The policy in config/policy.toml
    must still make the recorded decision on every recorded proposal, so `./nightshift replay` agrees with them."""
    import json as _json
    from pathlib import Path as _Path

    from nightshift_agent import replay as _replay
    from nightshift_agent.config import read_toml as _read

    root = _Path(__file__).resolve().parents[2]
    files = (sorted(root.glob("traces/eval*/*.jsonl")) + sorted(root.glob("traces/night-*/*/*.jsonl"))
             + sorted(root.glob("tests/trap-pack/traces/*/*.jsonl")) + sorted(root.glob("tests/trap/traces-*/*.jsonl")))
    assert len(files) >= 50
    decisions = 0
    for f in files:
        events = [_json.loads(line) for line in f.read_text().splitlines() if line.strip()]
        for r in _replay.replay(events, _read("policy")):
            decisions += 1
            assert r.same, (f.name, r.recorded, r.replayed)
    assert decisions > 0

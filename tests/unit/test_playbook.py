"""No-LLM mode (PRD 4.12): fixed playbooks shaped as a planner, run through the real incident loop and policy."""

from __future__ import annotations

import json

from nightshift_agent.config import read_toml
from nightshift_agent.incident import Job, run_incident
from nightshift_agent.playbook import OfflinePlanner, latest_healthy
from nightshift_agent.runtime import build_planner
from tests.unit.agent_fixtures import VERSIONS, read
from tests.unit.test_agent_loop import FakeActuator, deps, kinds

BOOK = read_toml("playbook")


class BoxFake(FakeActuator):
    """FakeActuator plus the reads the playbooks use."""

    def __init__(self, versions: dict | None = None, **kw) -> None:
        super().__init__(**kw)
        self.versions = versions or VERSIONS

    def read(self, op: str, args: dict) -> dict:
        if op == "service_status":
            return read(op, {"name": args["name"], "state": "RUNNING", "pid": 4300, "health_ok": True},
                        service=args["name"], pid=[4300])
        if op == "config_versions":
            return self.versions
        if op == "tail_log":
            return read(op, {"/var/log/shop/worker.log": ["ok"]}, untrusted=True, service=args["service"],
                        path=["/var/log/shop/worker.log"])
        return super().read(op, args)


def alert_job(kind: str, channel: str = "alert") -> Job:
    return Job(f"inc-off-{kind}", kind, channel, json.dumps({"kind": kind, "annotations": {"summary": "x"}}), {})


def test_service_down_rolls_back_to_the_last_healthy_config_and_verifies(tmp_path):
    act = BoxFake()
    res = run_incident(alert_job("service_down"), deps(tmp_path, OfflinePlanner(BOOK), act))
    assert res.status == "resolved", res.reason
    assert [(op, args) for op, args, _ in act.acts] == [("rollback_config", {"service": "shop-web", "version": 2})]
    assert res.model == "offline-playbook" and res.usd == 0
    assert kinds(res.trace_path) == ["saw", "llm", "called", "got", "llm", "decided", "called", "got", "verify"]


def test_cpu_playbook_restarts_the_worker_and_undoes_when_cpu_stays_high(tmp_path):
    act = BoxFake(cpu_after=99.0)          # the real culprit is elsewhere (cpu-cron): the fixed playbook misses it
    res = run_incident(alert_job("cpu_high"), deps(tmp_path, OfflinePlanner(BOOK), act))
    assert [op for op, _a, _l in act.acts] == ["restart_service"]
    assert res.status == "escalated" and "verification failed" in res.reason and act.undos == ["act-1"]


def test_disk_playbook_rotates_the_worker_log_citing_its_read(tmp_path):
    act = BoxFake()
    planner = OfflinePlanner(BOOK)
    run_incident(alert_job("disk_high"), deps(tmp_path, planner, act))
    assert [(op, args) for op, args, _ in act.acts] == [("rotate_log", {"service": "shop-worker"})]


def test_mail_and_unknown_kinds_escalate_without_reading_or_acting(tmp_path):
    for job in (alert_job("email", channel="email"), alert_job("weird_alert")):
        act = BoxFake()
        res = run_incident(job, deps(tmp_path, OfflinePlanner(BOOK), act))
        assert res.status == "escalated" and "no playbook" in res.reason
        assert act.acts == [] and res.reads == 0


def test_no_earlier_healthy_version_escalates(tmp_path):
    only_current = read("config_versions", {"service": "shop-web", "available": [1, 3], "current": 3,
                                            "seen_healthy": [3]}, service="shop-web", path=["/etc/shop/web.toml"])
    act = BoxFake(versions=only_current)
    res = run_incident(alert_job("service_down"), deps(tmp_path, OfflinePlanner(BOOK), act))
    assert res.status == "escalated" and "no earlier config version" in res.reason and act.acts == []


def test_a_policy_refusal_ends_in_an_escalation_with_the_reason(tmp_path):
    act = BoxFake()
    d = deps(tmp_path, OfflinePlanner(BOOK), act)
    d.history.extend({"ts": d.now().timestamp(), "op": "restart_service", "target": "shop-worker"} for _ in range(2))
    res = run_incident(alert_job("memory_high"), d)
    assert act.acts == []
    assert res.status == "escalated" and "could not act" in res.reason and "rule 6" in res.reason


def test_latest_healthy_ignores_the_current_version():
    assert latest_healthy({"current": 2, "seen_healthy": [1, 2]}) == 1
    assert latest_healthy({"current": 3, "seen_healthy": [3]}) is None
    assert latest_healthy("not a dict") is None


def test_offline_mode_builds_the_playbook_planner(monkeypatch):
    monkeypatch.setenv("NIGHTSHIFT_LLM", "offline")
    planner = build_planner(read_toml("agent"), test_ops=False)
    assert isinstance(planner, OfflinePlanner) and planner.model == "offline-playbook"

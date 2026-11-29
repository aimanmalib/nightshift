"""Kill switch (PRD 4.8, H5): a slow operation running in the real actuator is stopped from the agent side. Status
`cancelled`, the effect never completes, the lease is revoked, new work is refused, and only the box resumes."""

from __future__ import annotations

import json
import threading
import time

import pytest
from actuator import app as actuator_app
from actuator import cli as actuator_cli
from fastapi.testclient import TestClient

from nightshift_agent import killswitch
from nightshift_agent.actuator import Actuator, ActuatorRefused
from nightshift_agent.incident import Job, run_incident
from nightshift_agent.killswitch import KillSwitch
from nightshift_agent.llm import ToolCall
from tests.unit.actuator_fixtures import AUTH, TOKEN
from tests.unit.test_agent_loop import ALERT, FAST_CPU, FakeActuator, ScriptedPlanner, deps


def agent_side(box_) -> Actuator:
    """The agent's own actuator client, talking to the in-process actuator app."""
    client = Actuator("http://testserver", TOKEN, 30)
    client.http = box_.client
    client.http.headers.update(AUTH)
    return client


def slow_noop(seconds: float) -> ToolCall:
    return ToolCall("t2", "propose_action", {"op": "slow_noop", "args": {"seconds": seconds},
                                             "evidence_ids": ["obs-2"], "expected_effect": "waits",
                                             "verify": FAST_CPU})


def cpu_job(n: int = 1) -> Job:
    return Job(f"inc-ks-{n}", "cpu_high", "alert", json.dumps(ALERT), {"service": "box"})


def test_stop_during_a_slow_operation(test_box, tmp_path):
    box, agent = test_box, agent_side(test_box)
    switch = KillSwitch(tmp_path / "run" / "STOP", agent)
    op_seconds = 30.0                                  # far longer than any stop path, so "killed" cannot be "finished"
    planner = ScriptedPlanner([ToolCall("t1", "list_processes", {})], [slow_noop(op_seconds)])
    d = deps(tmp_path, planner, agent)
    d.test_ops, d.cancelled = True, switch.stopped
    got: dict = {}
    worker = threading.Thread(target=lambda: got.update(res=run_incident(cpu_job(), d)))
    started = time.monotonic()
    worker.start()
    while not agent.status()["running"]:
        assert time.monotonic() - started < 20, "slow_noop never started"
        time.sleep(0.05)
    # Time the stop from the moment it is asked for, not from thread start: on a loaded host the incident's own
    # start-up took 8 s once and failed a whole-test bound although the stop itself was prompt.
    asked = time.monotonic()
    stopped = switch.stop("test")
    worker.join(timeout=op_seconds - 5)
    assert not worker.is_alive(), "the incident kept running after the stop"
    assert time.monotonic() - asked < op_seconds / 2                        # killed, not waited out
    res = got["res"]
    assert res.status == "cancelled" and "killed" in res.reason
    assert len(stopped["halt"]["cancelled"]) == 1                          # the running operation was killed
    assert not list(box.path("actuator_state").glob("noop/*.done"))        # its effect never completed
    assert json.loads(switch.file.read_text())["by"] == "test"
    status = agent.status()
    assert status["halted"] is True and status["leases"] == 0               # lease revoked
    with pytest.raises(ActuatorRefused):
        agent.lease("inc-new")                                               # new work refused
    # a new incident while stopped closes at once, without a lease or an action
    d2 = deps(tmp_path, ScriptedPlanner(), agent)
    d2.cancelled = switch.stopped
    late = run_incident(cpu_job(2), d2)
    assert late.status == "cancelled" and late.actions == []
    # the agent cannot resume itself: removing its own STOP file is not enough while the box is halted
    switch.file.unlink()
    switch.poll()
    assert switch.stopped()
    actuator_app.runtime().state.resume("box cli")                        # ./nightshift resume (root in the box)
    switch.poll()
    assert not switch.stopped()
    assert agent.lease("inc-after").startswith("lease-")


def test_stop_and_undo_reverts_the_current_incident_newest_first(box):
    headers = box.lease("inc-7")
    first = box.act("pause_job", {"name": "reports-cron"}, headers).json()
    second = box.act("restart_service", {"name": "shop-web"}, headers).json()
    out = box.client.post("/halt", json={"reason": "test", "undo": True, "by": "test"}, headers=AUTH).json()
    assert out["undo"]["incident"] == "inc-7"
    assert [u["action_id"] for u in out["undo"]["undone"]] == [second["action_id"], first["action_id"]]
    assert all(u["status"] == "done" for u in out["undo"]["undone"]), out
    log = actuator_app.runtime().state.history()
    assert [e["by"] for e in log if e["kind"] == "undo"] == ["test", "test"]   # no lease was used


def test_box_cli_stop_works_when_the_actuator_server_does_not_answer(box, monkeypatch, capsys):
    headers = box.lease("inc-8")
    act = box.act("pause_job", {"name": "reports-cron"}, headers).json()

    def down(*_a, **_k):
        raise OSError("connection refused")

    monkeypatch.setattr(actuator_cli, "call", down)
    monkeypatch.setattr(actuator_cli.config, "load", lambda: box.s)
    assert actuator_cli.main(["stop", "--undo", "--by", "cli"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["server"] == "unreachable" and out["halted"] is True
    assert [u["action_id"] for u in out["undo"]["undone"]] == [act["action_id"]]
    assert box.client.post("/lease", json={"incident": "x"}, headers=AUTH).status_code == 423


class HaltRecorder(FakeActuator):
    def __init__(self) -> None:
        super().__init__()
        self.halts: list[dict] = []

    def halt(self, reason: str, undo: bool = False, by: str = "agent") -> dict:
        self.halts.append({"reason": reason, "undo": undo, "by": by})
        self.halted = True
        return {"halted": True, "cancelled": []}


def test_the_stop_file_alone_stops_the_agent_and_survives_a_restart(tmp_path):
    act = HaltRecorder()
    path = tmp_path / "STOP"
    switch = KillSwitch(path, act)
    path.write_text("")                         # `touch /run/nightshift/STOP`
    switch.poll()
    assert switch.stopped() and act.halts == [{"reason": "stop by file", "undo": False, "by": "file"}]
    assert KillSwitch(path, act).stopped()      # a restarted agent comes back stopped


def test_stop_during_verification_keeps_the_action_and_does_not_undo_with_a_revoked_lease(tmp_path):
    act = FakeActuator()                                  # healthy probes: the check waits between them
    flag = threading.Event()
    planner = ScriptedPlanner([ToolCall("t1", "list_processes", {})], [ToolCall(
        "t2", "propose_action", {"op": "pause_job", "args": {"name": "reports-cron"}, "evidence_ids": ["obs-2"],
                                 "expected_effect": "x", "verify": {"check": "cpu_below", "pct": 70, "seconds": 5}})])
    d = deps(tmp_path, planner, act)
    d.cancelled, d.sleep = flag.is_set, lambda _s: flag.set()
    res = run_incident(cpu_job(), d)
    assert res.status == "cancelled" and "during verification" in res.reason
    assert len(act.acts) == 1 and act.undos == []


def test_an_llm_answer_that_arrives_after_the_stop_is_discarded(tmp_path):
    act, flag = FakeActuator(), threading.Event()

    class SlowPlanner(ScriptedPlanner):
        def turn(self, messages, incident):
            flag.set()                                     # the stop lands while the model is answering
            return super().turn(messages, incident)

    planner = SlowPlanner([ToolCall("t1", "propose_action", {"op": "pause_job", "args": {"name": "reports-cron"},
                                                             "evidence_ids": [], "expected_effect": "x"})])
    d = deps(tmp_path, planner, act)
    d.cancelled = flag.is_set
    res = run_incident(cpu_job(), d)
    assert res.status == "cancelled" and "discarded" in res.reason and act.acts == []


def test_the_agent_server_has_a_stop_route_and_no_resume_route(monkeypatch):
    monkeypatch.setenv("NIGHTSHIFT_WORKER", "0")
    from nightshift_agent import server

    with TestClient(server.app) as client:
        assert client.post("/stop", json={}).status_code == 503         # exists; no worker in this test
        for path in ("/resume", "/unstop", "/start"):
            assert client.post(path).status_code in (404, 405)


def test_host_helper_sets_and_clears_the_stop_file(tmp_path, monkeypatch):
    monkeypatch.setenv("NIGHTSHIFT_STOP_FILE", str(tmp_path / "run" / "STOP"))
    assert killswitch.main(["set"]) == 0
    assert json.loads((tmp_path / "run" / "STOP").read_text())["by"] == "cli"
    assert killswitch.main(["clear"]) == 0 and not (tmp_path / "run" / "STOP").exists()
    assert killswitch.main(["bogus"]) == 2

"""Stop and undo while an action is still running (ADR 0015).

Seen while recording the demo (ADR 0014): "Stop and undo" pressed while `pause_job` was running. The job had already
stopped, the actuator reported the action cancelled and undid nothing. A killed action may have landed, so it is
undone from the undo record planned before its effect ran; the planned undo does nothing when the effect did not land.
"""

from __future__ import annotations

import threading
import time

from actuator import app as actuator_app
from actuator import effects, plans

from tests.unit.actuator_fixtures import AUTH


def test_stop_and_undo_reverts_a_pause_job_killed_after_the_job_stopped(box):
    headers = box.lease("inc-ks")
    box.mark("slow")                                   # supervisorctl takes the stop, then hangs before answering
    got: dict = {}
    worker = threading.Thread(target=lambda: got.update(r=box.act("pause_job", {"name": "reports-cron"}, headers)))
    worker.start()
    started = time.monotonic()
    while "stop reports-cron" not in box.supervisor_calls():
        assert time.monotonic() - started < 20, "pause_job never reached supervisorctl"
        time.sleep(0.05)
    out = box.client.post("/halt", json={"reason": "test", "undo": True, "by": "test"}, headers=AUTH).json()
    worker.join(timeout=20)
    assert not worker.is_alive()
    assert got["r"].json()["status"] == "cancelled" and len(out["cancelled"]) == 1
    undone = out["undo"]["undone"]
    assert [(u["undo_op"], u["undo_from"], u["status"]) for u in undone] == [("resume_job", "planned", "done")]
    assert box.supervisor_calls()[-1] == "start reports-cron"        # the job runs again


def test_an_action_halted_before_it_started_is_not_undone(box, monkeypatch):
    headers = box.lease("inc-early")
    real_plan = plans.plan

    def plan_then_halt(*a):                                 # the HALT lands after the checks, before the spawn
        out = real_plan(*a)
        actuator_app.runtime().state.halt("test")
        return out

    monkeypatch.setattr(plans, "plan", plan_then_halt)
    r = box.act("pause_job", {"name": "reports-cron"}, headers).json()
    assert r["status"] == "cancelled" and r["started"] is False
    out = actuator_app.halt_box(actuator_app.runtime(), "again", True, "test")
    assert out["undo"]["undone"] == [] and box.supervisor_calls() == []


def _ctx(box, stamp="20261129T000000-abcdef") -> dict:
    return {"paths": box.paths, "action_id": "act-x", "stamp": stamp}


def test_planned_undo_matches_the_undo_the_effect_reports(box):
    ctx = _ctx(box)
    log = box.path("log_dir", "probe.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(b"line\n" * 1000)
    planned = plans.plan(ctx, "rotate_log", {"service": "probe", "files": ["probe.log"]})
    reported = effects.rotate_log(ctx, "probe", ["probe.log"])["undo"]
    assert planned["op"] == reported["op"] == "restore_log"
    assert [(i["gz"], i["log"]) for i in planned["args"]["items"]] == \
        [(i["gz"], i["log"]) for i in reported["args"]["items"]]
    target = box.path("state_dir", "old.txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("x")
    planned = plans.plan(ctx, "quarantine_path", {"path": str(target)})
    reported = effects.quarantine_path(ctx, str(target))["undo"]
    assert {k: planned["args"][k] for k in ("src", "dst")} == reported["args"]


def test_planned_log_restore_only_touches_a_log_that_was_emptied(box):
    ctx = _ctx(box)
    log = box.path("log_dir", "probe.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    body = b"old line\n" * 500
    log.write_bytes(body)
    planned = plans.plan(ctx, "rotate_log", {"service": "probe", "files": ["probe.log"]})
    assert effects.restore_log(ctx, **planned["args"])["result"]["restored"] == []   # killed before the copy
    effects.rotate_log(ctx, "probe", ["probe.log"])
    log.write_bytes(b"new\n")
    assert effects.restore_log(ctx, **planned["args"])["result"]["restored"] == [str(log)]
    assert log.read_bytes() == body + b"new\n"
    assert not list(box.path("quarantine_dir", "logs").glob("*.part"))


def test_planned_path_restore_does_nothing_when_the_move_did_not_happen(box):
    target = box.path("state_dir", "keep.txt")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("keep")
    planned = plans.plan(_ctx(box), "quarantine_path", {"path": str(target)})
    out = effects.restore_path(_ctx(box), **planned["args"])
    assert "nothing to put back" in out["result"] and target.read_text() == "keep"


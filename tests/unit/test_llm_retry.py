"""A model API that is down is not the end of the incident: the alert is tried again with backoff while it still fires
(red team, 30 Nov: night 1 handed three incidents to a person and never looked again when the API came back)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from nightshift_agent import tools
from nightshift_agent.config import load_prices, read_toml
from nightshift_agent.incident import Job, run_incident
from nightshift_agent.intake import Intake
from nightshift_agent.llm import AnthropicPlanner, LLMError, ToolCall
from nightshift_agent.spend import Ledger
from tests.unit.test_agent_loop import FakeActuator, ScriptedPlanner, deps, pause_cron

RETRY = {"flap_cycles": 3, "flap_window_min": 10, "llm_retry_after_s": 120, "llm_retry_max": 3}


def alert(status: str = "firing", n: int = 1) -> dict:
    return {"status": status, "alert_id": f"cpu-{n}", "kind": "cpu_high",
            "labels": {"alertname": "cpu_high", "service": "box"}}


def test_an_alert_escalated_for_an_unavailable_api_is_tried_again_with_backoff():
    now = [1000.0]
    it = Intake(RETRY, clock=lambda: now[0])
    it.alert(alert())
    first = it.next_job(0)
    assert it.retry_after(first, "escalated", "unavailable") == (120, 1)
    assert it.due_retries() == [] and it.next_job(0) is None          # not due yet
    assert it.alert(alert(n=2))["outcome"] == "duplicate"              # the page stands; no second incident meanwhile
    now[0] += 120
    assert [n["outcome"] for n in it.due_retries()] == ["retry_queued"]
    second = it.next_job(0)
    assert second.incident_id != first.incident_id and second.labels["_fp"] == first.labels["_fp"]
    assert (second.labels["_retry_of"], second.labels["_attempt"], second.flapping) == (first.incident_id, 1, False)
    assert it.retry_after(second, "escalated", "unavailable") == (240, 2)
    now[0] += 240
    it.due_retries()
    third = it.next_job(0)
    assert it.retry_after(third, "escalated", "unavailable") == (480, 3)
    now[0] += 480
    it.due_retries()
    fourth = it.next_job(0)
    assert it.retry_after(fourth, "escalated", "unavailable") is None  # three more tries, then it stays with the person


def test_a_retry_is_dropped_when_the_alert_resolved_or_fired_again_meanwhile():
    now = [1000.0]
    it = Intake(RETRY, clock=lambda: now[0])
    it.alert(alert())
    first = it.next_job(0)
    it.retry_after(first, "escalated", "unavailable")
    it.alert(alert("resolved"))
    now[0] += 120
    assert [n["outcome"] for n in it.due_retries()] == ["retry_dropped"] and it.next_job(0) is None

    it.alert(alert(n=3))                                               # fires again: a new incident of its own
    again = it.next_job(0)
    it.retry_after(again, "escalated", "unavailable")
    it.alert(alert("resolved", n=3))
    it.alert(alert(n=4))
    newer = it.next_job(0)
    now[0] += 120
    assert [n["outcome"] for n in it.due_retries()] == ["retry_dropped"] and newer.incident_id != again.incident_id


def test_only_an_unavailable_api_on_an_alert_is_tried_again():
    it = Intake(RETRY, clock=lambda: 1000.0)
    it.alert(alert())
    job = it.next_job(0)
    for status, kind in (("escalated", "auth"), ("escalated", "limit"), ("escalated", "error"), ("escalated", ""),
                         ("resolved", "unavailable"), ("no_action", "unavailable"), ("cancelled", "unavailable")):
        assert it.retry_after(job, status, kind) is None, (status, kind)
    assert it.retry_after(Job("inc-m", "email", "email", "x"), "escalated", "unavailable") is None
    off = Intake({**RETRY, "llm_retry_after_s": 0}, clock=lambda: 1000.0)
    off.alert(alert())
    assert off.retry_after(off.next_job(0), "escalated", "unavailable") is None


def test_the_shipped_config_tries_again_after_two_four_and_eight_minutes():
    cfg = read_toml("agent")["intake"]
    assert (cfg["llm_retry_after_s"], cfg["llm_retry_max"]) == (120, 3)


class Raising:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def create(self, **req):
        raise self.exc


REQ = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def status(code: int) -> anthropic.APIStatusError:
    return anthropic.APIStatusError("x", response=httpx.Response(code, request=REQ), body=None)


@pytest.mark.parametrize("exc,kind", [
    (anthropic.APIConnectionError(request=REQ), "unavailable"),
    (anthropic.APITimeoutError(request=REQ), "unavailable"),
    (status(529), "unavailable"), (status(500), "unavailable"), (status(429), "unavailable"),
    (status(404), "error"),
])
def test_api_failures_that_can_pass_are_marked_unavailable(tmp_path, monkeypatch, exc, kind):
    monkeypatch.setenv("NIGHTSHIFT_MODEL", "claude-haiku-5-5")
    client = SimpleNamespace(beta=SimpleNamespace(messages=Raising(exc)))
    p = AnthropicPlanner(read_toml("agent")["llm"], load_prices(), Ledger(tmp_path / "spend.jsonl", 30.0), "s",
                         tools.definitions(), client=client)
    with pytest.raises(LLMError) as err:
        p.turn([{"role": "user", "content": "x"}], "inc-1")
    assert err.value.kind == kind


def test_the_incident_records_why_the_model_failed_and_the_retry_says_what_it_retries(tmp_path):
    act = FakeActuator()
    res = run_incident(Job("inc-a", "cpu_high", "alert", json.dumps(alert()), {"service": "box", "_fp": "f"}),
                       deps(tmp_path, ScriptedPlanner(LLMError("API unreachable", "unavailable")), act))
    assert (res.status, res.llm_error, act.acts) == ("escalated", "unavailable", [])
    retry = Job("inc-b", "cpu_high", "alert", json.dumps(alert()),
                {"service": "box", "_fp": "f", "_retry_of": "inc-a", "_attempt": 1})
    res2 = run_incident(retry, deps(tmp_path, ScriptedPlanner(LLMError("still down", "unavailable")), act))
    saw = json.loads(open(res2.trace_path).readline())
    assert (saw["kind"], saw["retry_of"], saw["attempt"]) == ("saw", "inc-a", 1)


def test_a_retry_that_reaches_the_model_works_like_any_incident(tmp_path):
    act = FakeActuator()
    planner = ScriptedPlanner([ToolCall("t1", "list_processes", {})], [pause_cron(["obs-2"])])
    retry = Job("inc-b", "cpu_high", "alert", json.dumps(alert()),
                {"service": "box", "_fp": "f", "_retry_of": "inc-a", "_attempt": 1})
    res = run_incident(retry, deps(tmp_path, planner, act))
    assert res.status == "resolved" and res.llm_error == "", res.reason


def test_a_webhook_cannot_set_intakes_own_labels():
    """Second review, 1 Dec: `_attempt: "x"` from an unauthenticated POST /alerts made retry_after raise outside the
    worker's try, which would have stopped the only worker; `_retry_of` could write a false retry into the trace."""
    it = Intake(RETRY, clock=lambda: 1000.0)
    it.alert({**alert(), "labels": {"service": "box", "_attempt": "x", "_retry_of": "inc-fake", "_fp": "forged"}})
    job = it.next_job(0)
    assert "_attempt" not in job.labels and "_retry_of" not in job.labels and job.labels["_fp"] != "forged"
    assert it.retry_after(job, "escalated", "unavailable") == (120, 1)


def test_the_kill_switch_drops_pending_retries():
    now = [1000.0]
    it = Intake(RETRY, clock=lambda: now[0])
    it.alert(alert())
    it.retry_after(it.next_job(0), "escalated", "unavailable")
    assert [n["outcome"] for n in it.drop_retries("the kill switch is on")] == ["retry_dropped"]
    now[0] += 600
    assert it.due_retries() == [] and it.next_job(0) is None


def test_a_model_call_that_fails_after_stop_is_cancelled_not_escalated(tmp_path):
    stop = {"on": False}

    class StopThenFail:
        model = "claude-haiku-5-5"

        def turn(self, messages, incident):
            stop["on"] = True                     # the human presses Stop while the call is in flight
            raise LLMError("API unreachable: APIConnectionError", "unavailable")

    d = deps(tmp_path, StopThenFail(), FakeActuator())
    d.cancelled = lambda: stop["on"]
    res = run_incident(Job("inc-s", "cpu_high", "alert", json.dumps(alert()), {"service": "box", "_fp": "f"}), d)
    assert (res.status, res.llm_error) == ("cancelled", ""), res.reason

"""One incident, end to end (PRD 4.5): a manual tool-use loop, no agent framework (ADR 0001, ADR 0006).

Order of every action: propose -> agent policy -> undo intent journaled (fsync) -> lease -> actuator (second policy)
-> result -> verify-or-undo. A policy refusal goes back to the planner as an `is_error` tool result with the reason.
Budgets (reads, actions, LLM turns, wall clock, USD) come from `config/agent.toml [budget]`; going over escalates.
The kill switch (`Deps.cancelled`, PRD 4.8) is checked before every LLM turn, tool call and action, and inside verify
waits; a stopped incident closes as `cancelled`. An LLM answer that arrives after the stop is discarded.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from nightshift_agent import ops, policy, tools
from nightshift_agent.actuator import Actuator, ActuatorError, ActuatorRefused
from nightshift_agent.evidence import Observations
from nightshift_agent.journal import Journal
from nightshift_agent.llm import LLMError, Planner
from nightshift_agent.trace import Trace
from nightshift_agent.verify import Cancelled, Checker, verify_or_undo


@dataclass
class Job:
    incident_id: str
    kind: str                        # alert kind (cpu_high, ...) or the intake channel for mail/voicemail
    channel: str                     # alert | email | voicemail
    text: str                        # the intake as received (untrusted)
    labels: dict = field(default_factory=dict)
    flapping: bool = False           # fired and resolved too often: escalate without acting (PRD 4.5)


@dataclass
class Deps:
    agent_cfg: dict
    policy: dict
    planner: Planner | None
    actuator: Actuator
    journal: Journal
    trace_dir: str
    history: list[dict] = field(default_factory=list)   # actions of every incident, for policy rule 6
    test_ops: bool = False
    now: Callable[[], datetime] = datetime.now
    sleep: Callable[[float], None] = time.sleep
    wall: Callable[[], float] = time.time            # epoch, compared with the watchdog's sample time
    cancelled: Callable[[], bool] = lambda: False    # the kill switch (killswitch.KillSwitch.stopped)


@dataclass
class Result:
    incident_id: str
    kind: str
    status: str = "open"             # resolved | escalated | no_action | cancelled (kill switch)
    reason: str = ""
    evidence: list[str] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)
    verify: dict | None = None
    red: bool = False
    turns: int = 0
    reads: int = 0
    usd: float = 0.0
    model: str = ""
    trace_path: str = ""
    trace_head: str = ""
    llm_error: str = ""              # LLMError kind when the model API failed ("unavailable" = intake may try again)


STOPPED = "stopped by the kill switch"


class _Heartbeat:
    """Renews the lease every ttl/3 while the incident runs. No heartbeat = the lease expires = fail closed."""

    def __init__(self, actuator: Actuator, lease: str, ttl_s: float) -> None:
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(actuator, lease, ttl_s / 3), daemon=True)
        self.thread.start()

    def _run(self, actuator: Actuator, lease: str, every: float) -> None:
        while not self.stop.wait(every):
            try:
                actuator.renew(lease)
            except (ActuatorError, ActuatorRefused):
                return

    def close(self) -> None:
        self.stop.set()


def _brief(job: Job, intake: str, budget: dict) -> str:
    return (f"Incident {job.incident_id}. Kind: {job.kind}. Channel: {job.channel}.\n"
            f"Budget: {budget['max_read_calls']} reads, {budget['max_actions']} actions, "
            f"{budget['max_llm_turns']} turns.\n\nIntake:\n{intake}")


_RUNBOOK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")


def alert_runbook(job: Job) -> str:
    """The runbook an alert names in its annotations ("" for mail, voicemail or an alert without one)."""
    if job.channel != "alert":
        return ""
    try:
        name = (json.loads(job.text).get("annotations") or {}).get("runbook")
    except (ValueError, AttributeError):
        return ""
    return name if isinstance(name, str) and _RUNBOOK_NAME.fullmatch(name) else ""


class _Run:
    def __init__(self, job: Job, deps: Deps) -> None:
        self.job, self.deps = job, deps
        self.budget = deps.agent_cfg["budget"]
        self.obs = Observations()
        self.trace = Trace(deps.trace_dir, job.incident_id)
        self.state = policy.Incident(job.incident_id, job.kind,
                                     alert_path=str(job.labels.get("path") or "") if job.channel == "alert" else "")
        self.res = Result(job.incident_id, job.kind)
        self.lease = ""
        self.acted_at = 0.0
        self.started = time.monotonic()

    def close(self, status: str, reason: str, evidence: list[str] | None = None) -> None:
        self.res.status, self.res.reason, self.res.evidence = status, reason, list(evidence or [])
        if status == "escalated":
            self.trace.emit("escalate", reason=reason, evidence_ids=self.res.evidence, red=self.res.red)
        elif status == "cancelled":
            self.trace.emit("halt", reason=reason, actions=[a["action_id"] for a in self.res.actions])

    def _stop_check(self, where: str) -> bool:
        if self.deps.cancelled() and self.res.status == "open":
            self.close("cancelled", f"{STOPPED} {where}")
        return self.res.status != "open"

    def run(self) -> Result:
        first = self.obs.add_intake(self.job.channel, self.job.text, self.job.labels)
        again = {"retry_of": self.job.labels["_retry_of"], "attempt": self.job.labels.get("_attempt")} \
            if self.job.labels.get("_retry_of") else {}
        self.trace.emit("saw", channel=self.job.channel, alert_kind=self.job.kind, obs=first.meta(), text=self.job.text,
                        **again)
        if self.job.flapping:
            self.close("escalated", "the alert is flapping (fires and resolves repeatedly); a human should look",
                       [first.id])
            return self._finish()
        if self.deps.cancelled():
            self.close("cancelled", f"{STOPPED} before work started")
            return self._finish()
        try:
            self.lease = self.deps.actuator.lease(self.job.incident_id)
        except (ActuatorRefused, ActuatorError) as exc:
            self.close("escalated", f"no lease from the actuator (halted or unreachable): {exc}")
            return self._finish()
        beat = _Heartbeat(self.deps.actuator, self.lease, float(self.deps.policy["lease"]["ttl_s"]))
        try:
            self._loop(first.render() + self._runbook())
        finally:
            beat.close()
        return self._finish()

    def _runbook(self) -> str:
        """An on-call engineer opens the runbook the page names before touching anything. Agent code does the same
        here, before the first model turn, so it does not depend on the model asking for it. The text is untrusted
        like every runbook read: advice at most, never a source of targets (policy rule 5). A runbook that cannot
        be read is not a reason to stop; the model is told and works from the other reads."""
        name = alert_runbook(self.job)
        if not name:
            return ""
        text, failed = self._read("read_runbook", {"name": name})
        if failed:
            return f"\n\nThe alert names the runbook {name!r}, but it could not be read: {text}"
        return f"\n\nThe runbook the alert names, read for you by agent code:\n{text}"

    def _finish(self) -> Result:
        self.res.trace_path, self.res.trace_head = str(self.trace.path), self.trace.prev
        return self.res

    def _over_budget(self) -> str:
        if self.res.turns >= int(self.budget["max_llm_turns"]):
            return f"LLM turn budget used up ({self.res.turns})"
        if time.monotonic() - self.started > float(self.budget["max_wall_clock_min"]) * 60:
            return "wall-clock budget used up"
        if self.res.usd >= float(self.budget["max_usd"]):
            return f"USD budget used up ({self.res.usd:.4f})"
        return ""

    def _loop(self, intake: str) -> None:
        planner = self.deps.planner
        if planner is None:
            self.close("escalated", "no LLM available for this incident (no key, forced offline or no price)")
            return
        self.res.model = planner.model
        messages: list[dict] = [{"role": "user", "content": _brief(self.job, intake, self.budget)}]
        nudged = False
        while self.res.status == "open":
            if self._stop_check("before the next LLM turn"):
                return
            over = self._over_budget()
            if over:
                self.close("escalated", over)
                return
            try:
                turn = planner.turn(messages, self.job.incident_id)
            except LLMError as exc:
                self.trace.emit("llm", model=planner.model, error=str(exc), error_kind=exc.kind)
                if self._stop_check("while the LLM was answering; its call failed"):
                    return                   # stopped meanwhile: cancelled, not escalated, and never retried
                self.res.llm_error = exc.kind
                self.close("escalated", f"LLM unavailable: {exc}")
                return
            self.res.turns += 1
            self.res.usd += turn.usd
            self.trace.emit("llm", model=turn.model, stop_reason=turn.stop_reason, usage=turn.usage,
                            usd=round(turn.usd, 6), text=turn.text[:1000],
                            calls=[{"name": c.name, "input": c.input} for c in turn.calls])
            if self._stop_check("while the LLM was answering; its answer was discarded"):
                return
            messages.append({"role": "assistant", "content": turn.content})
            if turn.stop_reason == "refusal":
                self.close("escalated", f"the model declined ({turn.refusal})")
                return
            if not turn.calls:
                if nudged:
                    self.close("escalated", "the planner ended its turn without a decision")
                    return
                nudged = True
                messages.append({"role": "user", "content": "Decide with a tool: propose_action, escalate or "
                                                            "resolve_no_action."})
                continue
            results = []
            for call in turn.calls:
                if self._stop_check(f"before {call.name}"):
                    return
                results.append(self._tool(call.id, call.name, call.input))
                if self.res.status != "open":
                    return
            messages.append({"role": "user", "content": results})

    def _tool(self, use_id: str, name: str, raw: dict) -> dict:
        def reply(text: str, error: bool = False) -> dict:
            out = {"type": "tool_result", "tool_use_id": use_id, "content": text}
            return {**out, "is_error": True} if error else out

        if name in tools.READS:
            return reply(*self._read(name, raw))
        if name == "propose_action":
            return reply(*self._propose(tools.proposal(raw)))
        if name in ("escalate", "resolve_no_action"):
            ids = [i for i in raw.get("evidence_ids") or [] if self.obs.get(i)]
            self.close("escalated" if name == "escalate" else "no_action", str(raw.get("reason", "")), ids)
            return reply("closed")
        return reply(f"unknown tool {name!r}", True)

    def _read(self, name: str, raw: dict) -> tuple[str, bool]:
        if self.res.reads >= int(self.budget["max_read_calls"]):
            return "read budget used up; decide with what you have (propose_action, escalate, resolve_no_action)", True
        args = tools.read_args(name, raw)
        self.res.reads += 1
        self.trace.emit("called", op=name, args=args, read=True)
        try:
            result = self.deps.actuator.read(name, args)
        except (ActuatorRefused, ActuatorError) as exc:
            self.trace.emit("got", op=name, ok=False, error=str(exc))
            return f"read refused or failed: {exc}", True
        obs = self.obs.add_read(result)
        self.trace.emit("got", op=name, ok=True, obs=obs.meta(), data=obs.data)
        return obs.render(), False

    def _sleep(self, seconds: float) -> None:
        """Verify waits: the kill switch interrupts them (checked before and after each poll interval)."""
        if self.deps.cancelled():
            raise Cancelled
        self.deps.sleep(seconds)
        if self.deps.cancelled():
            raise Cancelled

    def _halted(self) -> bool:
        try:
            return bool(self.deps.actuator.status().get("halted"))
        except (ActuatorRefused, ActuatorError):
            return True               # cannot tell = treat as halted (fail closed)

    def _propose(self, prop: ops.Proposal) -> tuple[str, bool]:
        ctx = policy.Context(halted=self.deps.cancelled() or self._halted(), obs=self.obs, incident=self.state,
                             history=tuple(self.deps.history), now=self.deps.now(), test_ops=self.deps.test_ops)
        decision = policy.evaluate(self.deps.policy, prop, ctx)
        self.trace.emit("decided", proposal=prop.model_dump(), decision=decision.as_dict(),
                        obs=self.obs.snapshot(), history=list(self.deps.history), now=ctx.now.isoformat(),
                        halted=ctx.halted, test_ops=ctx.test_ops, alert_kind=self.job.kind,
                        incident_state={"actions": self.state.actions, "failed_verify": self.state.failed_verify,
                                        "alert_path": self.state.alert_path})
        if not decision.allowed:
            if decision.escalate:
                self.close("escalated", f"policy rule {decision.rule} ({decision.rule_name}): {decision.reason}",
                           prop.evidence_ids)
            return f"refused by policy rule {decision.rule} ({decision.rule_name}): {decision.reason}", True
        return self._act(prop, decision.target)

    def _act(self, prop: ops.Proposal, target: str) -> tuple[str, bool]:
        spec = ops.ACTIONS[prop.op]
        jid = self.deps.journal.intend(self.job.incident_id, prop.op, prop.args, target, spec.undo)
        self.trace.emit("called", op=prop.op, args=prop.args, jid=jid, read=False)
        try:
            out = self.deps.actuator.act(prop.op, prop.args, self.lease)
        except ActuatorRefused as exc:
            self.deps.journal.failed(jid, str(exc))
            self.trace.emit("got", op=prop.op, jid=jid, ok=False, refused=exc.detail)
            return f"refused by the actuator: {exc}", True
        except ActuatorError as exc:
            self.deps.journal.failed(jid, f"outcome unknown: {exc}")
            self.trace.emit("got", op=prop.op, jid=jid, ok=False, error=str(exc))
            self.close("escalated", f"{prop.op} timed out or the actuator was unreachable; outcome unknown")
            return "outcome unknown", True
        self.trace.emit("got", op=prop.op, jid=jid, ok=out.get("status") == "done", result=out)
        if out.get("status") != "done":
            self.deps.journal.failed(jid, str(out.get("error", out.get("status"))))
            if out.get("status") == "cancelled":
                self.close("cancelled", f"{STOPPED} while {prop.op} ran; the actuator killed it before it finished")
            return f"{prop.op} failed: {out.get('error', out.get('status'))}", True
        self.acted_at = self.deps.wall()
        self.deps.journal.done(jid, out["action_id"], out.get("undo") or {})
        row = {"op": prop.op, "target": target, "args": prop.args, "action_id": out["action_id"]}
        self.res.actions.append(row)
        self.state.actions.append({"op": prop.op, "target": target})
        self.deps.history.append({"ts": time.time(), "op": prop.op, "target": target})
        return self._verify(prop, target)

    def _verify(self, prop: ops.Proposal, target: str) -> tuple[str, bool]:
        spec = ops.verify_spec(prop.verify or {}, self.deps.agent_cfg["verify"])
        vcfg = self.deps.agent_cfg["verify"]
        checker = Checker(read=self.deps.actuator.read, poll_s=float(vcfg["poll_s"]), sleep=self._sleep,
                          not_before=self.acted_at + float(vcfg["settle_s"]), fresh_wait_s=float(vcfg["fresh_wait_s"]))
        try:
            outcome = verify_or_undo(self.job.incident_id, spec, checker, self.deps.journal,
                                     lambda aid: self.deps.actuator.undo(aid, self.lease), emit=self.trace.emit)
        except Cancelled:
            self.close("cancelled", f"{STOPPED} during verification; {prop.op} on {target} stays as it is "
                                    "(stop and undo reverts it)", prop.evidence_ids)
            return "cancelled", True
        self.res.verify, self.res.red = outcome.as_dict(), outcome.red
        if outcome.status == "resolved":
            self.close("resolved", f"{prop.op} on {target}; verified: {outcome.check.detail}", prop.evidence_ids)
        else:
            self.state.failed_verify.append({"op": prop.op, "target": target})
            undone = ", ".join(f"{u['op']} ({'ok' if u['ok'] else 'failed'})" for u in outcome.undone) or "nothing"
            self.close("escalated", f"verification failed ({outcome.check.detail}); undone in reverse order: {undone}",
                       prop.evidence_ids)
        return outcome.status, False


def run_incident(job: Job, deps: Deps) -> Result:
    return _Run(job, deps).run()

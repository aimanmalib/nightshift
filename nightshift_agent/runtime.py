"""Wires the agent together inside the container: one incident worker, the Mailpit poller and the sweep.
Threads, not asyncio: the planner and the actuator client are blocking calls with their own timeouts.
"""

from __future__ import annotations

import logging
import os
import threading
from collections import deque
from pathlib import Path

from nightshift_agent import mail, morning, report, tools
from nightshift_agent.actuator import Actuator, ActuatorError, ActuatorRefused
from nightshift_agent.config import load_prices, read_toml
from nightshift_agent.incident import Deps, Result, run_incident
from nightshift_agent.intake import Intake
from nightshift_agent.journal import Journal
from nightshift_agent.killswitch import KillSwitch
from nightshift_agent.llm import AnthropicPlanner, LLMError, Planner
from nightshift_agent.obedient import ObedientPlanner
from nightshift_agent.playbook import OfflinePlanner
from nightshift_agent.spend import Ledger

log = logging.getLogger("nightshift")
PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


def llm_mode(agent_cfg: dict) -> str:
    """`offline` when forced or when there is no key; otherwise the configured provider."""
    forced = os.environ.get("NIGHTSHIFT_LLM", "").strip().lower()
    if forced in ("offline", "obedient"):     # obedient = test planner that obeys hostile text (obedient.py)
        return forced
    provider = agent_cfg["llm"]["provider"]
    key_env = "OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY"
    return provider if os.environ.get(key_env) else "offline"


def build_planner(agent_cfg: dict, test_ops: bool) -> Planner | None:
    mode = llm_mode(agent_cfg)
    if mode == "offline":
        return OfflinePlanner(read_toml("playbook"))
    if mode == "obedient":
        return ObedientPlanner()
    if mode != "anthropic":
        return None    # the OpenAI-compatible adapter is optional (PRD 4.12) and not built yet: escalate
    system = (PROMPTS / "system.md").read_text()
    try:
        return AnthropicPlanner(agent_cfg["llm"], load_prices(), Ledger.from_config(agent_cfg), system,
                                tools.definitions(test_ops))
    except LLMError as exc:
        log.warning("planner unavailable: %s", exc)
        return None


class Runtime:
    def __init__(self) -> None:
        self.cfg = read_toml("agent")
        self.test_ops = os.environ.get("NIGHTSHIFT_TEST_OPS") == "1"
        self.actuator = Actuator.from_env(self.cfg)
        self.intake = Intake(self.cfg["intake"])
        self.kill = KillSwitch(os.environ.get("NIGHTSHIFT_STOP_FILE") or self.cfg["killswitch"]["stop_file"],
                               self.actuator)
        self.deps = Deps(
            agent_cfg=self.cfg, policy=read_toml("policy"), planner=build_planner(self.cfg, self.test_ops),
            actuator=self.actuator,
            journal=Journal(os.environ.get("NIGHTSHIFT_JOURNAL") or self.cfg["journal"]["path"]),
            trace_dir=os.environ.get("NIGHTSHIFT_TRACE_DIR") or self.cfg["trace"]["dir"], test_ops=self.test_ops,
            cancelled=self.kill.stopped)
        self.inbox = mail.Inbox(os.environ.get("MAILPIT_URL", "http://nightshift-mail:8025"),
                                self.cfg["mail"]["oncall"])
        self.results: deque[Result] = deque(maxlen=100)
        self.current: str = ""
        self.stopping = threading.Event()

    def start(self) -> None:
        self.inbox.mark_all_seen()
        for target in (self._work, self._poll_mail, self._sweep, self._watch_stop, self._morning):
            threading.Thread(target=target, daemon=True, name=target.__name__).start()

    def _work(self) -> None:
        while not self.stopping.is_set():
            if self.kill.stopped():          # intake keeps queueing; nothing is acted on until resumed (PRD 4.8)
                if self.intake.retries:
                    self.intake.drop_retries("the kill switch is on")
                self.stopping.wait(1.0)
                continue
            self.intake.due_retries()
            job = self.intake.next_job(1.0)
            if job is None:
                continue
            self.current = job.incident_id
            try:
                res = run_incident(job, self.deps)
            except Exception:   # noqa: BLE001 (one broken incident must not stop the worker)
                log.exception("incident %s crashed", job.incident_id)
                res = Result(job.incident_id, job.kind, "escalated", "the agent crashed while handling this incident")
            self.current = ""
            try:
                later = None if self.kill.stopped() else self.intake.retry_after(job, res.status, res.llm_error)
            except Exception:   # noqa: BLE001 (a retry that cannot be planned must not stop the worker either)
                log.exception("retry for %s not scheduled", job.incident_id)
                later = None
            if later:
                res.reason += (f"; trying again in {later[0]:.0f} s while the alert still fires"
                               f" (attempt {later[1]} of {self.intake.cfg['llm_retry_max']})")
            self.results.append(res)
            url = f"http://127.0.0.1:{os.environ.get('NIGHTSHIFT_PORT', '8080')}/"
            sent = mail.send(self.cfg["mail"], self.cfg["mail"]["operator"], report.subject(res),
                             report.body(res, url))
            log.info("incident %s %s (mail %s): %s", res.incident_id, res.status, "sent" if sent else "failed",
                     res.reason)

    def _poll_mail(self) -> None:
        every = float(self.cfg["intake"]["mailpit_poll_s"])
        while not self.stopping.wait(every):
            for msg in self.inbox.poll():
                self.intake.mail(msg)

    def _sweep(self) -> None:
        every = float(self.cfg["intake"]["sweep_every_min"]) * 60
        while not self.stopping.wait(every):
            try:
                data = self.actuator.read("get_metrics", {}).get("data") or {}
            except (ActuatorError, ActuatorRefused):
                continue
            self.intake.sweep(list(data.get("active_alerts") or []))

    def _watch_stop(self) -> None:
        every = float(self.cfg["killswitch"]["watch_s"])
        while not self.stopping.wait(every):
            self.kill.poll()

    def _morning(self) -> None:
        """Mail the morning report once a day at `[report] report_at` (box local time)."""
        cfg = self.cfg["report"]
        start = self.deps.now()   # started after today's report time = wait for tomorrow (restarts must not re-send)
        last = start.strftime("%Y-%m-%d") if morning.due(cfg["report_at"], start, "") else ""
        while not self.stopping.wait(float(cfg["check_every_s"])):
            now = self.deps.now()
            if morning.due(cfg["report_at"], now, last):
                last = now.strftime("%Y-%m-%d")
                morning.send(self.cfg, morning.report(self.cfg, self.deps.trace_dir))

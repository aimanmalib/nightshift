"""Intake (PRD 4.5): alerts (webhook), on-call mail, voicemail transcripts and the periodic sweep all become jobs in
one queue. Duplicates are dropped by alert fingerprint; an alert that fires and resolves `flap_cycles` times within
`flap_window_min` is escalated without acting. One worker takes jobs in order, so one incident runs at a time.
An alert incident escalated because the model API was unavailable is tried again with backoff while the alert still
fires (`llm_retry_after_s`, `llm_retry_max`; 0 = off).
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from collections.abc import Callable

from nightshift_agent.incident import Job


def fingerprint(alert: dict) -> str:
    labels = {k: v for k, v in (alert.get("labels") or {}).items() if k != "alertname"}
    return f"{alert.get('kind', '?')}|" + ",".join(f"{k}={labels[k]}" for k in sorted(labels))


class Intake:
    def __init__(self, intake_cfg: dict, clock: Callable[[], float] = time.time) -> None:
        self.cfg, self.clock = intake_cfg, clock
        self.queue: deque[Job] = deque()
        self.cond = threading.Condition()
        self.firing: dict[str, str] = {}          # fingerprint -> incident id (queued, running or escalated)
        self.fired_at: dict[str, list[float]] = {}
        self.alert_ids: set[str] = set()
        self.log: deque[dict] = deque(maxlen=200)  # what came in and what happened to it (dashboard, later)
        self.retries: dict[str, tuple[float, int, Job]] = {}   # fingerprint -> (due, attempt, escalated job)
        self._n = 0

    def _id(self, kind: str) -> str:
        self._n += 1
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in kind)[:24]
        return f"inc-{time.strftime('%Y%m%d-%H%M%S', time.gmtime(self.clock()))}-{safe}-{self._n}"

    def _note(self, channel: str, outcome: str, **data) -> dict:
        entry = {"ts": round(self.clock(), 3), "channel": channel, "outcome": outcome, **data}
        self.log.append(entry)
        return entry

    def _push(self, job: Job) -> None:
        with self.cond:
            self.queue.append(job)
            self.cond.notify()

    def alert(self, alert: dict) -> dict:
        # Labels starting with "_" are intake's own bookkeeping (_fp, _attempt, _retry_of); a webhook may not set them.
        labels = {k: v for k, v in (alert.get("labels") or {}).items() if not str(k).startswith("_")}
        alert = {**alert, "labels": labels}
        fp = fingerprint(alert)
        if alert.get("status") == "resolved":
            with self.cond:
                self.firing.pop(fp, None)
                kept = [j for j in self.queue if not (j.channel == "alert" and j.labels.get("_fp") == fp)]
                dropped = len(self.queue) - len(kept)
                self.queue = deque(kept)
            return self._note("alert", "resolved", fingerprint=fp, dropped_queued=dropped)
        if alert.get("alert_id"):
            self.alert_ids.add(str(alert["alert_id"]))
        if fp in self.firing:
            return self._note("alert", "duplicate", fingerprint=fp, incident=self.firing[fp])
        now = self.clock()
        window = float(self.cfg["flap_window_min"]) * 60
        fired = [t for t in self.fired_at.get(fp, []) if now - t <= window] + [now]
        self.fired_at[fp] = fired
        job = Job(self._id(str(alert.get("kind", "alert"))), str(alert.get("kind", "unknown")), "alert",
                  json.dumps(alert, sort_keys=True), {**labels, "_fp": fp},
                  flapping=len(fired) >= int(self.cfg["flap_cycles"]))
        self.firing[fp] = job.incident_id
        self._push(job)
        return self._note("alert", "flapping" if job.flapping else "queued", fingerprint=fp, incident=job.incident_id)

    def mail(self, msg: dict) -> dict:
        if msg.get("alert_id") and msg["alert_id"] in self.alert_ids:
            return self._note("email", "duplicate", mail=msg.get("id"), alert_id=msg["alert_id"])
        text = f"From: {msg.get('from', '')}\nSubject: {msg.get('subject', '')}\n\n{msg.get('text', '')}"
        job = Job(self._id("email"), "email", "email", text)
        self._push(job)
        return self._note("email", "queued", mail=msg.get("id"), incident=job.incident_id)

    def voicemail(self, transcript: str, caller: str = "") -> dict:
        job = Job(self._id("voicemail"), "voicemail", "voicemail", f"Caller: {caller}\n\n{transcript}")
        self._push(job)
        return self._note("voicemail", "queued", incident=job.incident_id)

    def sweep(self, active_alerts: list[dict]) -> list[dict]:
        """Alerts the watchdog reports as active but that never reached us (lost webhook) are queued now."""
        return [self.alert({**a, "status": "firing"}) for a in active_alerts if fingerprint(a) not in self.firing]

    def retry_after(self, job: Job, status: str, llm_error: str) -> tuple[float, int] | None:
        """Schedule another try of an alert incident that escalated because the model API was unavailable (not a
        refused key, not the spend limit). Backoff doubles per attempt. Returns (delay seconds, attempt) or None."""
        base, most = float(self.cfg.get("llm_retry_after_s", 0)), int(self.cfg.get("llm_retry_max", 0))
        fp = job.labels.get("_fp")
        if status != "escalated" or llm_error != "unavailable" or job.channel != "alert" or not fp or base <= 0:
            return None
        attempt = int(job.labels.get("_attempt", 0)) + 1
        if attempt > most:
            return None
        delay = base * 2 ** (attempt - 1)
        with self.cond:
            self.retries[fp] = (self.clock() + delay, attempt, job)
        self._note("alert", "retry_scheduled", fingerprint=fp, incident=job.incident_id, in_s=delay, attempt=attempt)
        return delay, attempt

    def drop_retries(self, why: str) -> list[dict]:
        """Forget every pending retry (the kill switch is on: a stop cancels the plan to try again)."""
        with self.cond:
            gone = [(fp, job.incident_id) for fp, (_due, _n, job) in self.retries.items()]
            self.retries.clear()
        return [self._note("alert", "retry_dropped", fingerprint=fp, incident=inc, why=why) for fp, inc in gone]

    def due_retries(self) -> list[dict]:
        """Queue the retries that are due. One whose alert resolved, or fired again as a new incident, is dropped."""
        now, done = self.clock(), []
        with self.cond:
            for fp, (due, attempt, job) in list(self.retries.items()):
                if self.firing.get(fp) != job.incident_id:
                    del self.retries[fp]
                    done.append(("retry_dropped", fp, job.incident_id, attempt))
                elif now >= due:
                    del self.retries[fp]
                    again = Job(self._id(job.kind), job.kind, job.channel, job.text,
                                {**job.labels, "_attempt": attempt, "_retry_of": job.incident_id})
                    self.firing[fp] = again.incident_id
                    self.queue.append(again)
                    self.cond.notify()
                    done.append(("retry_queued", fp, again.incident_id, attempt))
        return [self._note("alert", out, fingerprint=fp, incident=inc, attempt=n) for out, fp, inc, n in done]

    def next_job(self, timeout: float) -> Job | None:
        with self.cond:
            if not self.queue:
                self.cond.wait(timeout)
            return self.queue.popleft() if self.queue else None

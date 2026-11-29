"""Client for the actuator in the box (PRD 4.3). The agent holds only this bearer token; it has no Docker socket and
no shell. Every call has the timeout from `config/agent.toml [actuator]`; a timeout counts as a failure.
"""

from __future__ import annotations

import os

import httpx


class ActuatorRefused(RuntimeError):
    """The actuator's own policy (second layer), a missing lease or HALT refused the call."""

    def __init__(self, detail: dict | str) -> None:
        self.detail = detail if isinstance(detail, dict) else {"reason": str(detail)}
        super().__init__(self.detail.get("reason", "refused"))


class ActuatorError(RuntimeError):
    pass


class Actuator:
    def __init__(self, url: str, token: str, timeout_s: float, transport: httpx.BaseTransport | None = None) -> None:
        self.http = httpx.Client(base_url=url.rstrip("/"), timeout=timeout_s, transport=transport,
                                 headers={"Authorization": f"Bearer {token}"})

    @classmethod
    def from_env(cls, agent_cfg: dict) -> Actuator:
        return cls(os.environ.get("ACTUATOR_URL", "http://nightshift-box:7070"),
                   os.environ.get("ACTUATOR_TOKEN", ""), float(agent_cfg["actuator"]["timeout_s"]))

    def _call(self, method: str, path: str, json: dict | None = None, lease: str | None = None) -> dict:
        headers = {"X-Lease": lease} if lease else None
        try:
            resp = self.http.request(method, path, json=json, headers=headers)
        except httpx.HTTPError as exc:
            raise ActuatorError(f"actuator unreachable or timed out: {type(exc).__name__}") from exc
        if resp.status_code in (403, 404, 422, 423):   # 423 = halted
            try:
                detail = resp.json().get("detail")
            except ValueError:
                detail = resp.text[:200]
            raise ActuatorRefused(detail if isinstance(detail, dict) else {"reason": str(detail)})
        if resp.status_code >= 400:
            raise ActuatorError(f"actuator HTTP {resp.status_code}")
        return resp.json()

    def read(self, op: str, args: dict) -> dict:
        return self._call("POST", f"/read/{op}", json=args)

    def status(self) -> dict:
        return self._call("GET", "/status")

    def lease(self, incident: str) -> str:
        return self._call("POST", "/lease", json={"incident": incident})["lease"]

    def renew(self, lease: str) -> None:
        self._call("POST", "/lease/renew", lease=lease)

    def act(self, op: str, args: dict, lease: str) -> dict:
        return self._call("POST", f"/act/{op}", json=args, lease=lease)

    def undo(self, action_id: str, lease: str) -> tuple[bool, str]:
        out = self._call("POST", "/undo", json={"action_id": action_id}, lease=lease)
        return out.get("status") == "done", str(out.get("result") or out.get("error") or out.get("status"))

    def halt(self, reason: str, undo: bool = False, by: str = "agent") -> dict:
        return self._call("POST", "/halt", json={"reason": reason, "undo": undo, "by": by})

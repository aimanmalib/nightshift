"""No-LLM mode (PRD 4.12): fixed playbooks from `config/playbook.toml`, shaped as a planner.

`OfflinePlanner` answers the same `turn(messages, incident)` calls as the Anthropic planner, so its proposals go
through the same policy, undo journal, actuator and verify-or-undo (incident.py). It is deterministic and labelled
`offline-playbook` in traces, mail and the dashboard. It is a baseline for the ablation (H6), not a recording.

Turn 1: the playbook's reads (or `escalate` when there is no playbook for this kind or channel).
Turn 2: one `propose_action`, citing every read as evidence; `$latest_healthy` comes from a `config_versions` read.
Turn 3 (only after a refusal or a failed read): `escalate` with the reason.
"""

from __future__ import annotations

import json
import re

from nightshift_agent.llm import ToolCall, Turn

_KIND = re.compile(r"Kind: (\S+)\. Channel: (\S+)\.")   # the brief line written by incident._brief


def _escalate(reason: str, evidence: list[str] | None = None) -> dict:
    return {"name": "escalate", "input": {"reason": reason, "evidence_ids": evidence or []}}


def _results(message: dict) -> list[tuple[dict, object, bool, str]]:
    """Tool results of one user message as (obs head, obs data, is_error, raw text)."""
    out = []
    content = message.get("content")
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, dict) or block.get("type") != "tool_result":
            continue
        text = str(block.get("content", ""))
        head, data = {}, None
        first, _, rest = text.partition("\n")
        try:
            head = json.loads(first)
            data = json.loads(rest) if rest and not rest.startswith("<untrusted") else rest
        except ValueError:
            pass
        out.append((head if isinstance(head, dict) else {}, data, bool(block.get("is_error")), text))
    return out


def latest_healthy(data: object) -> int | None:
    if not isinstance(data, dict):
        return None
    current = data.get("current")
    good = [v for v in data.get("seen_healthy") or [] if isinstance(v, int) and v != current]
    return max(good) if good else None


class OfflinePlanner:
    def __init__(self, book: dict) -> None:
        self.model = str(book.get("model", "offline-playbook"))
        self.book = {k: v for k, v in book.items() if isinstance(v, dict)}

    def turn(self, messages: list[dict], incident: str) -> Turn:
        step = sum(1 for m in messages if m.get("role") == "assistant")
        found = _KIND.search(str(messages[0].get("content", ""))) if messages else None
        kind, channel = (found.group(1), found.group(2)) if found else ("", "")
        play = self.book.get(kind) if channel == "alert" else None
        if play is None:
            calls = [_escalate(f"offline mode has no playbook for {kind or 'this'} ({channel or 'unknown'} intake); "
                               "a human should look")]
        elif step == 0:
            calls = [{"name": r["tool"], "input": dict(r.get("args", {}))} for r in play["reads"]]
        elif step == 1:
            calls = [self._propose(kind, play, _results(messages[-1]))]
        else:
            last = _results(messages[-1])
            why = last[-1][3] if last else "no answer"
            calls = [_escalate(f"the offline playbook for {kind} could not act: {why[:300]}")]
        tool_calls = [ToolCall(f"offline-{incident}-{step}-{i}", c["name"], c["input"]) for i, c in enumerate(calls)]
        content = [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in tool_calls]
        return Turn(content=content, calls=tool_calls, text=f"offline playbook, step {step + 1}",
                    stop_reason="tool_use", model=self.model)

    def _propose(self, kind: str, play: dict, reads: list[tuple[dict, object, bool, str]]) -> dict:
        failed = [text for _h, _d, err, text in reads if err]
        if failed or not reads:
            return _escalate(f"the offline playbook for {kind} could not read the box: {(failed or ['no result'])[0]}")
        evidence = [str(h["id"]) for h, _d, _e, _t in reads if h.get("id")]
        args = dict(play["action"].get("args", {}))
        for key, value in list(args.items()):
            if value == "$latest_healthy":
                versions = [d for h, d, _e, _t in reads if h.get("tool") == "config_versions"]
                found = latest_healthy(versions[-1]) if versions else None
                if found is None:
                    return _escalate(f"offline playbook for {kind}: no earlier config version was seen healthy",
                                     evidence)
                args[key] = found
        return {"name": "propose_action", "input": {
            "op": play["action"]["op"], "args": args, "evidence_ids": evidence,
            "expected_effect": str(play.get("expected", "")), "verify": dict(play.get("verify", {}))}}

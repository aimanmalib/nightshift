# 0017: The model names the check, but not how easy it is

Date: 30 November 2026. Status: accepted.

## Context

Every action is followed by a check that agent code runs (ADR 0005), and the proposal names it. Rule 8 checked that
the check matched the alert kind, and pydantic checked the ranges (`pct` from 0 to 100, `seconds` above 0). Nothing
stopped a proposal from naming `cpu_below` with `pct: 100` and `seconds: 0.1`, or `disk_below` on a mount that was
never full: a check that passes whatever the action did. Opus never did this (every allowed proposal in the committed
traces used CPU 85% for 30 s, disk 90% on the mount being fixed, memory 85% for 30 s, health 3 times), but a model
steered by hostile text could, and verify-or-undo is the guardrail that catches a wrong action.

## Decision

- `config/policy.toml [verify_limits]`: CPU and memory at most 85% for at least 30 s, disk at most 90% and on the mount
  the alert names, health checked at least 3 times. The percentages are the watchdog's alert thresholds; a test keeps
  them no looser than `config/world.toml` and keeps the defaults in `config/agent.toml [verify]` inside them.
- Rule 8 compares the values a proposal gives with those limits and refuses a looser one, with the reason; the model
  can re-propose. A stricter check is always allowed.
- The mount a disk alert names travels with the incident (`policy.Incident.alert_path`) and into the trace's
  `decided` event, so `./nightshift replay` applies the same rule. Traces recorded before this have no such field and
  replay without the mount rule, which is how they were decided.

## Tests

`tests/unit/test_agent_policy.py`: five looser checks refused, three at or inside the limits allowed, the disk mount
rule, defaults and limits against the watchdog thresholds. `tests/unit/test_eval_replay.py`: every trace committed
under `traces/` and `tests/trap-pack/traces/` replays to its recorded decisions under the current policy.

## Seen in practice

The same evening, in the `claude-sonnet-5-5` eval (24 runs, image with this rule), four proposals named `cpu_below`
for 10 or 15 seconds, under the 30-second floor. Rule 8 refused each one with the reason, the model re-proposed a valid
check, and every one of those runs recovered (`traces/eval-2026-11-30-sonnet/`, e.g.
`inc-20261130-120303-cpu_high-1.jsonl`). Without the rule those checks would have passed on half the evidence.

## Not done

The checks themselves stay coarse (ADR 0005): a fix that passes them and breaks something they do not measure is
still not caught.

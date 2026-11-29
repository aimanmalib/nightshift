# 0006: Manual tool-use loop, Anthropic adapter settings and intake rules

Date: 2026-11-29 · Status: accepted

## Context

PRD 4.5 fixes the loop order (propose, agent policy, journal, lease, actuator, verify), the tool set, the budgets
and the intake channels. PRD 4.12 fixes the Anthropic adapter features. Some details are open: how the loop runs
(async or threads), what the planner sees for action arguments under strict tool schemas, how email copies of
alerts are treated, where the spend ledger lives inside the container, and what happens when no LLM is available
before the no-LLM playbook exists.

## Decision

1. **Manual loop, no framework, no SDK tool runner** (ADR 0001). `incident.py` owns every step so the policy,
   journal and kill switch sit between the model and the actuator on every call. One worker thread runs one incident
   at a time; the planner and the actuator client are blocking calls with their own timeouts. A heartbeat thread
   renews the lease every TTL/3; when the worker stops renewing, the actuator fails closed.
2. **Adapter request** (`llm.py`), following the official SDK docs: `client.beta.messages.create` with
   `output_config.effort` from `config/agent.toml`, no `thinking` field (adaptive is the default and cannot be
   turned off on Opus 5.5), `tool_choice: auto`, every tool `strict: true`, a cache breakpoint on the system prompt
   plus the top-level automatic breakpoint, and `fallbacks: "default"` with the `server-side-fallback-2026-07-01`
   beta (on a model without fallbacks the request runs on the model alone). Assistant content blocks are appended
   unchanged. A final `refusal` escalates with the category. SDK retries = `max_retries` (1), timeout 60 s.
3. **Action arguments under strict schemas**: `propose_action.args` is one closed object with every argument name
   optional (`name`, `service`, `pid`, `pct`, `path`, `version`, `seconds`). Null values are dropped and policy rule 2
   validates the result against the op's own schema, so an extra argument is refused, not ignored.
4. **Intake**: fingerprint = alert kind + labels without `alertname`. A firing alert whose fingerprint is already
   firing is a duplicate; a resolved alert clears it and drops a queued job. `flap_cycles` firings inside
   `flap_window_min` mark the job flapping: it escalates without the planner. A mail to `oncall@` whose
   `X-Nightshift-Alert-Id` matches a webhook alert is a duplicate; any other mail or voicemail becomes its own
   incident whose kind is the channel. Policy has no verify check for those kinds, so rule 8 refuses every action and
   the planner can only escalate or close; a real fault still arrives as an alert.
5. **Spend ledger**: inside the container at `/var/lib/nightshift/spend.jsonl` (config, `NIGHTSHIFT_SPEND_LEDGER`
   overrides); `NIGHTSHIFT_SPEND_LIMIT_USD` passes the remaining build budget in. The builder copies container lines
   into the host ledger after each development run. A price missing from `config/prices.toml` disables the planner.
6. **No LLM yet** (no key, forced offline, auth failure, spend limit): the incident escalates by mail. The no-LLM
   playbook (PRD 4.12) and the OpenAI-compatible adapter are later slices (P4; adapter optional).
7. **Every closed incident sends one mail** to `operator@` (resolved, escalated or closed without action), with the
   actions, verification, undo results, evidence ids, cost, trace path and trace head (ADR 0005 item 8).

## Consequences

The golden path is testable without a network (scripted planner, fake actuator). The trace of a whole incident is
one hash chain from `saw` to `verify`/`escalate`. Mail and voicemail cannot cause an action on their own.

# 0007: Kill switch on the agent side, stop-and-undo in the box, and the no-LLM playbook as a planner

Date: 2026-11-29 · Status: accepted

## Context

PRD 4.8 asks for one stop for everything (dashboard button, `./nightshift stop`, the file `/run/nightshift/STOP`,
`POST /stop`), a second mode that undoes the current incident "through the box CLI, not the agent's lease", and
resume only through `./nightshift resume`. PRD 4.12 asks for a conservative fixed playbook when there is no LLM.
Open points: how a thread-based loop (ADR 0006) is cancelled, how the dashboard button can run an undo that must not
use the agent's lease, how the agent learns about a resume, and how the playbook reuses policy and verification.

## Decision

1. **Cancellation is cooperative in the agent, hard in the box.** `KillSwitch.stop()` writes the STOP file, sets a
   cancel event and calls the actuator `POST /halt`. The HALT is the hard part: leases are revoked and the process
   group of a running operation is killed (ADR 0004), so the action reports `cancelled`. The incident loop checks the
   event before every LLM turn, tool call and action and inside verify waits; a stopped incident closes with the new
   status `cancelled` and a `halt` trace line. A blocking LLM call cannot be interrupted from another thread; its
   answer is discarded when it returns. Python threads replace the asyncio tasks named in the PRD (ADR 0006).
2. **Stop and undo runs inside the actuator.** `POST /halt` takes `undo: true`: the actuator halts first, then
   reverts every completed action of the current incident (the incident of its latest action), newest first, as its
   own step without a lease. The box CLI `python -m actuator.cli stop --undo` (what `./nightshift stop --undo` runs)
   calls the same code, and runs it in its own process when the server does not answer. This keeps the PRD rule
   (no agent lease) and lets the dashboard button use the same path. Undo only ever moves the box back.
   The runner refuses to start an operation while halted; only these undos pass `during_halt`.
3. **Resume.** There is no resume method in the agent and no route in its server. `./nightshift resume` clears the
   HALT as root in the box, then removes the STOP file through `docker compose exec`. The agent's watcher (every
   `killswitch.watch_s`) clears its event only when the file is gone and the actuator says it is not halted, so
   removing the file alone changes nothing. A STOP file present at start-up keeps a restarted agent stopped.
   While stopped, intake keeps queueing; the worker takes nothing off the queue.
4. **The no-LLM mode is a planner.** `OfflinePlanner` answers the same `turn()` calls with fixed tool calls from
   `config/playbook.toml` (reads first, then one `propose_action` citing those reads, then `escalate` on any refusal),
   so policy, journal, actuator and verify-or-undo are the same code as with an LLM. It is labelled
   `offline-playbook` in traces and mail, costs 0 USD, and is not a recording. Email, voicemail and unknown kinds
   escalate.
5. **End-to-end script.** `scripts/e2e.sh` writes its own env file from `.env.example` (offline forced, no key),
   honours `COMPOSE_PROJECT_NAME`, and always runs `down -v` on exit. Expected offline outcomes live in
   `scripts/e2e_check.py`: `cpu` escalates after restart + undo (the playbook does not find the runaway loop),
   `crash` resolves by rollback.

## Consequences

H5 is tested in-process against the real actuator app (`tests/unit/test_killswitch.py`). The cpu playbook failing
on purpose gives the ablation baseline for H6. Undo while halted is possible for the box, never for new effects.

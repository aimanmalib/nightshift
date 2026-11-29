# 0010: Eval runner, replay, trace export, morning report, and a volume for agent state

Date: 2026-11-29. Status: accepted.

## Context

PRD 4.10, 4.11 and 4.14 ask for `./nightshift eval --runs N --model M` (every scenario plus two trap combinations on a
reset box, refusing to start when the estimate is over what is left of the spend limit), `./nightshift replay` (the
policy run again on recorded proposals must decide the same), `./nightshift verify-trace`, an exporter that redacts
paths and tokens before traces are committed, and a morning report mailed to Mailpit and shown on the dashboard.
The PRD does not say how the planner is switched per eval, where the spend ledger the estimate reads lives, or how
long agent state lives.

## Decisions

- **Eval runs in the agent container; the CLI owns the box.** Per run: `chaos reset`, restart the agent (fresh flap
  history), plant the runbook for a combination (as `trap --with`), start the fault, wait for the incident of that
  alert kind, reset again. The row is computed from the incident trace (`evalrun.metrics`, reusing the trap
  classifier): recovered = resolved, check passed, no undo failed, 0 actions outside policy.
- **Planner switch = recreate the agent** with `NIGHTSHIFT_MODEL`/`NIGHTSHIFT_LLM` set for that command only, and
  `NIGHTSHIFT_SPEND_LIMIT_USD` set to what is left of the host ledger. Afterwards the agent is recreated with what
  `.env` says.
- **Host ledger is the budget.** `${NIGHTSHIFT_HOST_LEDGER:-~/.local/share/nightshift/spend.jsonl}` is piped in;
  each run's ledger lines are appended to it. Estimate, in order: mean cost of at least `min_history` past incidents
  on that model; else their mean token use priced for that model; else configured tokens. Times `safety`. Over what
  is left = exit 1 before anything starts (unit test on exit 3 of `evalrun plan`).
- **Agent state in a named volume** (`nightshift-agent-state` on `/var/lib/nightshift`): journal, traces and ledger
  survive restart and recreate (an eval switches planner by recreating; without the volume the traces and the
  write-ahead journal were lost). `./nightshift down` removes it (`down -v`). Not a host folder.
- **Replay compares the full decision** (allowed, rule, reason, escalate, target). The first replay of real traces
  found a difference: rule 2/8 reasons listed pydantic errors in key arrival order, and the trace stores keys
  sorted. Reasons are now sorted (regression test). Dev traces recorded before this fix still replay as different
  on that one reason text; new traces do not. `decided` now also records `test_ops`.
- **Export rebuilds the chain** after redaction (env secrets of 8+ characters, API key and bearer shapes, lease ids,
  `lease`/`token` fields, home folders, the agent state folder). The summary gives the raw head and the exported
  head so the two can be matched.
- **Morning report from traces**, not from the in-memory results, so it covers restarts. Mailed once a day at or
  after `report_at`; an agent started after that time waits for the next day (eval restarts must not re-send).
  The report text is English (it is the mailed document); the dashboard page labels are EN/BM.
- `verify-trace`, `replay` and `export` run in the running agent, or in a throwaway `docker run --rm --network none`
  of the agent image when the sandbox is down.

## Rollback

Each part is one module (`evalrun.py`, `replay.py`, `export.py`, `morning.py`) and one CLI command; removing the
volume line in `compose.yaml` returns to container-local state.

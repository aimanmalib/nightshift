# 0015: Undo planned before an action runs, used when a stop kills it

Date: 29 November 2026. Status: accepted.

## Context

ADR 0014 recorded a gap seen while recording the demo: "Stop and undo" pressed while `pause_job` was still running.
supervisord had already stopped the job, the HALT killed `supervisorctl` before it answered, the action was logged as
`cancelled`, and stop-and-undo skipped it because it only reverted actions with status `done`, using the undo record
the effect returns when it finishes. A killed effect never returns one. PRD 4.8 says the stop kills the operation
and "Stop and undo" reverts the incident; it does not say what happens to an effect that landed before the kill.

## Decision

- Before it spawns an effect, the actuator computes the undo record from what is there now (`box/actuator/plans.py`,
  reads only) and writes it into the action's log entry (`undo_planned`), next to the existing write-ahead entry.
- During a HALT with undo, an action that was cancelled, or that has no result yet (the request thread writes the
  result after the kill, so the undo can get there first), is reverted from its planned undo. A completed action still
  uses the undo its effect reported. `POST /undo` from the agent is unchanged: it only undoes completed actions.
- Each planned undo is safe when the effect did not land: `resume_job` and `resume_process` on something running do
  nothing; `restore_path` with `if_moved` does nothing while the original is still in place; `restore_log` with
  `if_rotated` restores only a log that was emptied (the compressed copy now gets its final name only when complete,
  and a log only grows, so a log at least as long as the copy was not emptied); `unthrottle_process` with no limiter
  pid stops any `cpulimit -p <pid>` it finds in `/proc`; `set_config` points the link back at the target it had.
- An effect the HALT stopped before it was spawned is logged `cancelled` with `started: false` and is not undone.
- Undo results carry `undo_from: reported | planned`, so the log shows which record was used.

## Tests

`tests/unit/test_planned_undo.py`: the recorded case (a fake `supervisorctl` that logs the stop, then hangs; HALT
with undo; the job is started again) fails on the old code and passes now; a HALT before the spawn undoes nothing;
the planned and reported undo records agree for `rotate_log` and `quarantine_path`; the conditional undos do nothing
when the effect did not land. Live: `tests/e2e/test_actuator_live.py` finds the real `cpulimit` by its command line.

## Not done

A live take of the exact race (real supervisord, stop pressed inside `pause_job`) was not repeated: the window is under
a second and could not be hit on purpose. The demo video is unchanged; its scene 4 shows an undo after the pause
completed (ADR 0014).

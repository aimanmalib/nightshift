# 0003: How the box world raises alerts and how chaos stops on its own

Date: 2026-11-29 · Status: accepted

## Context

PRD 4.2 fixes the box services, the watchdog thresholds and the chaos kinds, and says every chaos stops on its own
after 10 minutes to protect the host. Three details were left open: what "stops" means for faults that change state
once, what the watchdog does when supervisord does not answer, and how fast the slow faults can trip an alert.

## Decision

1. **Running faults carry a deadline.** `cpu`, `cpu-cron`, `disk` and `leak` are flag files in `/run/chaos` with an
   `until` time (`config/world.toml` `chaos.self_stop_after_s`, 600 s; `--for` may shorten it, never lengthen it).
   The worker and the reports job read the flag every tick and stop by themselves when it expires. The leak also
   has a ceiling (`leak_max_mb`) above the memory alert and below the 1 GiB box limit.
2. **One-shot faults are bounded, not timed.** `crash` (bad config symlink) and `disk-cache` (cache files plus the
   protected backup trap) consume nothing after they run, and the tmpfs sizes cap them. They stay until the agent
   fixes them or `chaos reset` runs, otherwise the box would heal itself before the agent acts.
3. **No answer from supervisord means "unknown", not "down".** The watchdog skips `service_down` when
   `supervisorctl` returns nothing, and a `STOPPED` program is a deliberate pause (the actuator's `pause_job`), not an
   outage. Only `FATAL`, `BACKOFF`, `EXITED`, a missing program, or a failing shop `/health` count.
4. **Alerts resolve after the same streak that raised them** (3 good samples), which damps flapping.
5. **Slow faults take longer than a minute.** At the PRD rates the `disk` fault needs about 75 s to pass 90 % of the
   64 MB log disk and the `leak` about 170 s to pass 85 % of 1 GiB. The end-to-end test allows 120 s and 240 s for
   those two and 60 s for the rest; the rates stay as the PRD sets them.

## Consequences

- `./nightshift chaos <kind>` and `./nightshift world` (the watchdog's live view) are available to judges and to tests.
- Undo: lower `self_stop_after_s` or change the rates in `config/world.toml`; no code holds those values.

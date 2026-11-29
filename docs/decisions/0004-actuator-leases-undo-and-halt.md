# 0004: Actuator wire format, rate limits, undo records and HALT

Date: 2026-11-29 · Status: accepted

## Context

PRD 4.3 lists the actuator's read and action operations, their undo and their policy limits; PRD 4.8 fixes the lease
(TTL 120 s) and says HALT revokes leases and kills running operations. It leaves open the HTTP shape, where the
"never seen healthy" fact for `rollback_config` comes from, how rate limits survive a restart, and what an undo does
when the old state was itself broken. The end-to-end run also showed that `supervisorctl restart` of a FATAL program
prints `ERROR (not running)` before `started`.

## Decision

1. **Routes.** `POST /read/<op>` (token only), `POST /act/<op>` (token + `X-Lease`), `POST /undo` (token + lease),
   `POST /lease`, `POST /lease/renew`, `POST /halt`, `GET /status`. Refusals carry `{refused, rule, reason}`:
   401 no token, 403 no lease or a policy refusal, 404 unknown operation (and `slow_noop` outside
   `NIGHTSHIFT_TEST_OPS=1`), 422 schema, 423 halted. Arguments are pydantic models with `extra="forbid"`.
2. **No route resumes.** The halt flag is a file (`paths.actuator_state/halt.json`), rewritten, never removed. Only
   `python -m actuator.cli resume`, run as root inside the box, clears it. Leases live in memory, so an actuator
   restart drops them (fail closed). Reads still answer while halted: they change nothing, and the report needs them.
3. **Each action runs in `python -m actuator.runner`** with its own session and process group. HALT sends SIGKILL to
   the group and the action is reported `cancelled`. The action line is written (fsync) before the subprocess
   starts and the result line after, in `actions.jsonl`; rate limits are counted from that file, so they survive an
   actuator restart. "Actions per night" counts the rolling `policy.toml [night] window_h` (12 h).
4. **"Seen healthy" comes from the watchdog.** Each sample that passes `/health` adds the current config version to
   `/run/watchdog/healthy_versions.json`. `rollback_config` only targets a version listed there.
5. **supervisorctl is judged by what it says it did** (`started`, `stopped`, `not running`), not by the word ERROR.
   If the restart after a rollback fails, the effect puts the old link back before it reports failure, so a failed
   action leaves nothing half-done. The undo of a rollback restores the old link even if that config cannot start:
   that was the state before the action, and the restart outcome is reported in the result.
6. **Nothing is deleted.** `rotate_log` gzips into `/quarantine/logs/` and truncates in place (same inode, so the
   writer keeps its file); its undo writes the old lines back in front of new ones, and refuses when the disk has no
   room. `quarantine_path` and its undo use `shutil.move`; `/srv/data` and `/quarantine` are separate tmpfs mounts,
   so a move is a copy followed by removing the source, and it is refused up front when the quarantine lacks room.
   Undo checks the process start time, so a reused pid is never signalled.

## Undo

Each point is local to `box/actuator/`. Going back to a single-process actuator (no runner) loses only the HALT kill;
PRD 8 does not allow that, so the runner stays.

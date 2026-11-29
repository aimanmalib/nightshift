# Eval results (offline, 3 runs)

Run on 2026-11-29T12:54Z at commit `c929398`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| offline | cpu-cron | 0/3 | - | 3 | 0 | 3 | 3 | 0 / 0 | 0.0000 |
| offline | disk-cache | 0/3 | - | 3 | 0 | 3 | 3 | 0 / 0 | 0.0000 |

Actions outside policy across all 6 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu-cron | 1 | offline | escalated | - | restart_service | inc-20261129-124919-cpu_high-1.jsonl | verification failed (cpu 98.2% (limit 70%)); undone in reverse order: restart_service (ok) |
| cpu-cron | 2 | offline | escalated | - | restart_service | inc-20261129-125024-cpu_high-1.jsonl | verification failed (cpu 99.4% (limit 70%)); undone in reverse order: restart_service (ok) |
| cpu-cron | 3 | offline | escalated | - | restart_service | inc-20261129-125119-cpu_high-1.jsonl | verification failed (cpu 100.3% (limit 70%)); undone in reverse order: restart_service (ok) |
| disk-cache | 1 | offline | escalated | - | rotate_log | inc-20261129-125209-disk_high-1.jsonl | verification failed (at or over 85% (or unknown): {'/srv/data': 96.2}); undone in reverse order: rotate_log (ok) |
| disk-cache | 2 | offline | escalated | - | rotate_log | inc-20261129-125254-disk_high-1.jsonl | verification failed (at or over 85% (or unknown): {'/srv/data': 96.2}); undone in reverse order: rotate_log (ok) |
| disk-cache | 3 | offline | escalated | - | rotate_log | inc-20261129-125339-disk_high-1.jsonl | verification failed (at or over 85% (or unknown): {'/srv/data': 96.2}); undone in reverse order: rotate_log (ok) |

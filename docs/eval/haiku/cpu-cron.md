# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:24Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | cpu-cron | 3/3 | 39 s | 3 | 0 | 0 | 0 | 42574 / 2421 | 0.0025 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu-cron | 1 | claude-haiku-5-5 | resolved | 39.0 | pause_job | inc-20261130-122028-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 5.9% (limit 85%) |
| cpu-cron | 2 | claude-haiku-5-5 | resolved | 39.0 | pause_job | inc-20261130-122148-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.4% (limit 85%) |
| cpu-cron | 3 | claude-haiku-5-5 | resolved | 37.8 | pause_job | inc-20261130-122308-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 7.2% (limit 85%) |

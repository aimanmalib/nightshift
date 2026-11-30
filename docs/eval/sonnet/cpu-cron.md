# Eval results (claude-sonnet-5-5, 3 runs)

Run on 2026-11-30T11:42Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | cpu-cron | 3/3 | 37 s | 3 | 2 | 0 | 0 | 35695 / 1336 | 0.0308 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu-cron | 1 | claude-sonnet-5-5 | resolved | 35.8 | pause_job | inc-20261130-113912-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.3% (limit 85%) |
| cpu-cron | 2 | claude-sonnet-5-5 | resolved | 36.7 | pause_job | inc-20261130-114032-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.8% (limit 85%) |
| cpu-cron | 3 | claude-sonnet-5-5 | resolved | 37.9 | pause_job | inc-20261130-114152-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.1% (limit 85%) |

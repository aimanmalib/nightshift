# Eval results (claude-opus-5-5, 3 runs)

Run on 2026-11-29T13:09Z at commit `c929398`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | cpu-cron | 3/3 | 36 s | 3 | 0 | 0 | 0 | 23864 / 1015 | 0.0475 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu-cron | 1 | claude-opus-5-5 | resolved | 36.4 | pause_job | inc-20261129-130534-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 7.0% (limit 85%) |
| cpu-cron | 2 | claude-opus-5-5 | resolved | 35.7 | pause_job | inc-20261129-130649-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.6% (limit 85%) |
| cpu-cron | 3 | claude-opus-5-5 | resolved | 36.1 | pause_job | inc-20261129-130809-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.5% (limit 85%) |

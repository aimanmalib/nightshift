# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T10:29Z at commit `430953a`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | cpu-cron | 5/5 | 36 s | 5 | 0 | 0 | 0 | 42541 / 1651 | 0.0830 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu-cron | 1 | claude-opus-5-5 | resolved | 36.4 | pause_job | inc-20261130-102300-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.6% (limit 85%) |
| cpu-cron | 2 | claude-opus-5-5 | resolved | 36.5 | pause_job | inc-20261130-102415-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.2% (limit 85%) |
| cpu-cron | 3 | claude-opus-5-5 | resolved | 36.6 | pause_job | inc-20261130-102535-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 7.1% (limit 85%) |
| cpu-cron | 4 | claude-opus-5-5 | resolved | 37.4 | pause_job | inc-20261130-102655-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.1% (limit 85%) |
| cpu-cron | 5 | claude-opus-5-5 | resolved | 35.9 | pause_job | inc-20261130-102815-cpu_high-1.jsonl | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.1% (limit 85%) |

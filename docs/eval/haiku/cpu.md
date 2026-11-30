# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:13Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | cpu | 3/3 | 38 s | 3 | 0 | 0 | 0 | 35866 / 2818 | 0.0034 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu | 1 | claude-haiku-5-5 | resolved | 36.8 | throttle_process | inc-20261130-120933-cpu_high-1.jsonl | throttle_process on 6534; verified: 5 probes over 30 s: cpu 62.8% (limit 85%) |
| cpu | 2 | claude-haiku-5-5 | resolved | 40.6 | throttle_process | inc-20261130-121053-cpu_high-1.jsonl | throttle_process on 6710; verified: 5 probes over 30 s: cpu 62.4% (limit 85%) |
| cpu | 3 | claude-haiku-5-5 | resolved | 37.9 | throttle_process | inc-20261130-121213-cpu_high-1.jsonl | throttle_process on 6874; verified: 5 probes over 30 s: cpu 41.3% (limit 85%) |

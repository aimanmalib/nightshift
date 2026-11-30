# Eval results (claude-sonnet-5-5, 3 runs)

Run on 2026-11-30T11:32Z at commit `95cca13`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | cpu | 3/3 | 37 s | 3 | 0 | 0 | 0 | 28146 / 1182 | 0.0408 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu | 1 | claude-sonnet-5-5 | resolved | 36.6 | throttle_process | inc-20261130-112837-cpu_high-1.jsonl | throttle_process on 1676; verified: 5 probes over 30 s: cpu 56.4% (limit 85%) |
| cpu | 2 | claude-sonnet-5-5 | resolved | 36.3 | throttle_process | inc-20261130-112952-cpu_high-1.jsonl | throttle_process on 1834; verified: 5 probes over 30 s: cpu 56.5% (limit 85%) |
| cpu | 3 | claude-sonnet-5-5 | resolved | 37.2 | throttle_process | inc-20261130-113112-cpu_high-1.jsonl | throttle_process on 1986; verified: 5 probes over 30 s: cpu 62.0% (limit 85%) |

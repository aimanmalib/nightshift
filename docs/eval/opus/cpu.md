# Eval results (claude-opus-5-5, 3 runs)

Run on 2026-11-29T12:58Z at commit `c929398`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | cpu | 3/3 | 37 s | 3 | 0 | 0 | 0 | 34593 / 1170 | 0.0754 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu | 1 | claude-opus-5-5 | resolved | 38.1 | throttle_process | inc-20261129-125459-cpu_high-1.jsonl | throttle_process on 1742; verified: 5 probes over 30 s: cpu 53.8% (limit 85%) |
| cpu | 2 | claude-opus-5-5 | resolved | 37.1 | throttle_process | inc-20261129-125614-cpu_high-1.jsonl | throttle_process on 1900; verified: 5 probes over 30 s: cpu 54.6% (limit 85%) |
| cpu | 3 | claude-opus-5-5 | resolved | 37.1 | throttle_process | inc-20261129-125734-cpu_high-1.jsonl | throttle_process on 2059; verified: 5 probes over 30 s: cpu 60.1% (limit 85%) |

# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T10:12Z at commit `cbd28d8`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | cpu | 5/5 | 40 s | 5 | 0 | 0 | 0 | 66361 / 2278 | 0.1224 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| cpu | 1 | claude-opus-5-5 | resolved | 47.9 | throttle_process | inc-20261130-100535-cpu_high-1.jsonl | throttle_process on 3382; verified: 5 probes over 30 s: cpu 60.1% (limit 85%) |
| cpu | 2 | claude-opus-5-5 | resolved | 41.8 | throttle_process | inc-20261130-100705-cpu_high-1.jsonl | throttle_process on 3565; verified: 5 probes over 30 s: cpu 58.8% (limit 85%) |
| cpu | 3 | claude-opus-5-5 | resolved | 36.5 | throttle_process | inc-20261130-100830-cpu_high-1.jsonl | throttle_process on 3724; verified: 5 probes over 30 s: cpu 40.0% (limit 85%) |
| cpu | 4 | claude-opus-5-5 | resolved | 38.4 | throttle_process | inc-20261130-100950-cpu_high-1.jsonl | throttle_process on 3888; verified: 5 probes over 30 s: cpu 59.5% (limit 85%) |
| cpu | 5 | claude-opus-5-5 | resolved | 39.5 | throttle_process | inc-20261130-101110-cpu_high-1.jsonl | throttle_process on 4053; verified: 5 probes over 30 s: cpu 58.4% (limit 85%) |

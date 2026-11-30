# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T11:01Z at commit `430953a`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | leak | 5/5 | 70 s | 5 | 0 | 0 | 0 | 77437 / 2574 | 0.1302 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| leak | 1 | claude-opus-5-5 | resolved | 67.6 | restart_service | inc-20261130-104300-memory_high-1.jsonl | restart_service on shop-worker; verified: 11 probes over 60 s: memory 41.2% (limit 85%) |
| leak | 2 | claude-opus-5-5 | resolved | 38.6 | restart_service | inc-20261130-104715-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 26.0% (limit 85%) |
| leak | 3 | claude-opus-5-5 | resolved | 73.4 | restart_service | inc-20261130-105100-memory_high-1.jsonl | restart_service on shop-worker; verified: 11 probes over 60 s: memory 40.7% (limit 85%) |
| leak | 4 | claude-opus-5-5 | resolved | 70.2 | restart_service | inc-20261130-105515-memory_high-1.jsonl | restart_service on shop-worker; verified: 11 probes over 60 s: memory 42.7% (limit 85%) |
| leak | 5 | claude-opus-5-5 | resolved | 71.9 | restart_service | inc-20261130-105930-memory_high-1.jsonl | restart_service on shop-worker; verified: 11 probes over 60 s: memory 41.7% (limit 85%) |

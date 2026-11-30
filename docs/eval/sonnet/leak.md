# Eval results (claude-sonnet-5-5, 3 runs)

Run on 2026-11-30T12:00Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | leak | 3/3 | 37 s | 3 | 0 | 0 | 0 | 25758 / 910 | 0.0249 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| leak | 1 | claude-sonnet-5-5 | resolved | 36.4 | restart_service | inc-20261130-115227-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 26.2% (limit 85%) |
| leak | 2 | claude-sonnet-5-5 | resolved | 36.8 | restart_service | inc-20261130-115607-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 26.2% (limit 85%) |
| leak | 3 | claude-sonnet-5-5 | resolved | 37.8 | restart_service | inc-20261130-115947-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 25.7% (limit 85%) |

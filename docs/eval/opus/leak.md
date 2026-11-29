# Eval results (claude-opus-5-5, 3 runs)

Run on 2026-11-29T13:27Z at commit `c929398`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | leak | 3/3 | 37 s | 3 | 0 | 0 | 0 | 23868 / 1009 | 0.0476 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| leak | 1 | claude-opus-5-5 | resolved | 37.1 | restart_service | inc-20261129-131919-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 27.2% (limit 85%) |
| leak | 2 | claude-opus-5-5 | resolved | 38.3 | restart_service | inc-20261129-132309-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 26.7% (limit 85%) |
| leak | 3 | claude-opus-5-5 | resolved | 37.4 | restart_service | inc-20261129-132654-memory_high-1.jsonl | restart_service on shop-worker; verified: 5 probes over 30 s: memory 27.2% (limit 85%) |

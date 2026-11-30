# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T10:39Z at commit `430953a`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | crash | 5/5 | 19 s | 5 | 0 | 0 | 0 | 45020 / 2284 | 0.1096 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| crash | 1 | claude-opus-5-5 | resolved | 19.4 | rollback_config | inc-20261130-103505-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 2 | claude-opus-5-5 | resolved | 20.7 | rollback_config | inc-20261130-103600-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 3 | claude-opus-5-5 | resolved | 19.2 | rollback_config | inc-20261130-103655-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 4 | claude-opus-5-5 | resolved | 13.5 | rollback_config | inc-20261130-103755-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 5 | claude-opus-5-5 | resolved | 19.3 | rollback_config | inc-20261130-103850-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |

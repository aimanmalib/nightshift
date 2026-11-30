# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:31Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | crash | 3/3 | 18 s | 3 | 0 | 0 | 0 | 27629 / 1620 | 0.0019 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| crash | 1 | claude-haiku-5-5 | resolved | 17.9 | rollback_config | inc-20261130-122837-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 2 | claude-haiku-5-5 | resolved | 18.2 | rollback_config | inc-20261130-122932-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |
| crash | 3 | claude-haiku-5-5 | resolved | 18.7 | rollback_config | inc-20261130-123037-service_down-1.jsonl | rollback_config on shop-web; verified: 3/3 probes healthy |

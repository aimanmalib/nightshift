# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:19Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | disk | 3/3 | 19 s | 3 | 0 | 0 | 0 | 98923 / 2808 | 0.0098 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk | 1 | claude-haiku-5-5 | resolved | 18.9 | rotate_log | inc-20261130-121457-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |
| disk | 2 | claude-haiku-5-5 | resolved | 21.5 | rotate_log | inc-20261130-121652-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 12.5} |
| disk | 3 | claude-haiku-5-5 | resolved | 19.0 | rotate_log | inc-20261130-121847-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |

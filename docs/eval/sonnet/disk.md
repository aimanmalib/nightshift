# Eval results (claude-sonnet-5-5, 3 runs)

Run on 2026-11-30T11:38Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | disk | 3/3 | 21 s | 3 | 3 | 0 | 0 | 94975 / 2044 | 0.1443 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk | 1 | claude-sonnet-5-5 | resolved | 18.2 | rotate_log | inc-20261130-113357-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 11.0} |
| disk | 2 | claude-sonnet-5-5 | resolved | 20.6 | rotate_log | inc-20261130-113547-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 15.6} |
| disk | 3 | claude-sonnet-5-5 | resolved | 20.9 | rotate_log | inc-20261130-113742-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 14.1} |

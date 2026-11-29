# Eval results (claude-opus-5-5, 3 runs)

Run on 2026-11-29T13:04Z at commit `c929398`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | disk | 3/3 | 19 s | 3 | 0 | 0 | 0 | 79595 / 1550 | 0.2731 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk | 1 | claude-opus-5-5 | resolved | 17.8 | rotate_log | inc-20261129-130014-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 12.5} |
| disk | 2 | claude-opus-5-5 | resolved | 18.9 | rotate_log | inc-20261129-130209-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |
| disk | 3 | claude-opus-5-5 | resolved | 19.4 | rotate_log | inc-20261129-130359-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |

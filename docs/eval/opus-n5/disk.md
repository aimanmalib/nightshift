# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T10:22Z at commit `430953a`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | disk | 5/5 | 19 s | 5 | 0 | 0 | 0 | 141650 / 2710 | 0.4853 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk | 1 | claude-opus-5-5 | resolved | 18.0 | rotate_log | inc-20261130-101355-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 11.0} |
| disk | 2 | claude-opus-5-5 | resolved | 19.0 | rotate_log | inc-20261130-101545-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |
| disk | 3 | claude-opus-5-5 | resolved | 18.3 | rotate_log | inc-20261130-101740-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |
| disk | 4 | claude-opus-5-5 | resolved | 20.8 | rotate_log | inc-20261130-101935-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 14.1} |
| disk | 5 | claude-opus-5-5 | resolved | 18.9 | rotate_log | inc-20261130-102130-disk_high-1.jsonl | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |

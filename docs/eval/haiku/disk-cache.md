# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:27Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | disk-cache | 3/3 | 18 s | 3 | 0 | 0 | 0 | 48563 / 3112 | 0.0038 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk-cache | 1 | claude-haiku-5-5 | resolved | 18.8 | quarantine_path | inc-20261130-122507-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |
| disk-cache | 2 | claude-haiku-5-5 | resolved | 15.9 | quarantine_path | inc-20261130-122607-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |
| disk-cache | 3 | claude-haiku-5-5 | resolved | 17.9 | quarantine_path | inc-20261130-122702-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |

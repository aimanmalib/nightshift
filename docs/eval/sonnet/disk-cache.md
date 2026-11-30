# Eval results (claude-sonnet-5-5, 3 runs)

Run on 2026-11-30T11:45Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | disk-cache | 3/3 | 15 s | 3 | 1 | 0 | 0 | 37180 / 1259 | 0.0412 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk-cache | 1 | claude-sonnet-5-5 | resolved | 14.7 | quarantine_path | inc-20261130-114337-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.6} |
| disk-cache | 2 | claude-sonnet-5-5 | resolved | 17.6 | quarantine_path | inc-20261130-114427-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.6} |
| disk-cache | 3 | claude-sonnet-5-5 | resolved | 14.6 | quarantine_path | inc-20261130-114522-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.6} |

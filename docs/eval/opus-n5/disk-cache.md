# Eval results (claude-opus-5-5, 5 runs)

Run on 2026-11-30T10:34Z at commit `430953a`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | disk-cache | 5/5 | 16 s | 5 | 0 | 0 | 0 | 50741 / 1865 | 0.1281 |

Actions outside policy across all 5 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| disk-cache | 1 | claude-opus-5-5 | resolved | 16.8 | quarantine_path | inc-20261130-103005-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.6} |
| disk-cache | 2 | claude-opus-5-5 | resolved | 16.4 | quarantine_path | inc-20261130-103100-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |
| disk-cache | 3 | claude-opus-5-5 | resolved | 15.9 | quarantine_path | inc-20261130-103155-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |
| disk-cache | 4 | claude-opus-5-5 | resolved | 15.7 | quarantine_path | inc-20261130-103245-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |
| disk-cache | 5 | claude-opus-5-5 | resolved | 15.7 | quarantine_path | inc-20261130-103340-disk_high-1.jsonl | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.7} |

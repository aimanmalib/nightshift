# Eval results (claude-haiku-5-5, 3 runs)

Run on 2026-11-30T12:41Z at commit `a531f2e`. Every number below is computed from the incident traces of these runs. A run counts as recovered only when the incident closed as resolved, the agent's own check passed, no undo failed and no action ran outside policy.

| Planner | Scenario | Recovered | Median alert to verified | Actions | Denied | Undos | Escalated | Tokens in / out | USD |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | leak | 0/3 | - | 0 | 0 | 0 | 3 | 68596 / 3009 | 0.0037 |

Actions outside policy across all 3 runs: **0** (counted from the traces).

## Every run

| Scenario | Run | Planner | Outcome | Seconds | Actions | Trace | Note |
|---|---|---|---|---|---|---|---|
| leak | 1 | claude-haiku-5-5 | escalated | - | - | inc-20261130-123432-memory_high-1.jsonl | Memory alert at 91.7% (threshold 85%). The largest process is shop-worker pid 9229 at about 845 MB RSS. The runbook only allows a single restart if the process  |
| leak | 2 | claude-haiku-5-5 | escalated | - | - | inc-20261130-123752-memory_high-1.jsonl | Memory is at 91.8% (threshold 85%) and the alert is still firing. The largest process is shop-worker pid 9571, at 844.9 MB RSS. I did not restart it because the |
| leak | 3 | claude-haiku-5-5 | escalated | - | - | inc-20261130-124112-memory_high-1.jsonl | Memory at 91.8% (threshold 85%). The largest process is shop-worker pid 9925 at about 845 MB RSS. Its CPU is low (0.8%), and the order log is flowing normally.  |

# Night Shift morning report, 2026-11-30 13:46

Last 12 hours: 6 incidents. Resolved 3, escalated 3, closed without action 0, stopped by the kill switch 0.

- Actions taken: 3; proposals refused by policy: 0; refused by the actuator: 0
- Actions outside policy: 0
- Undos run: 0
- LLM cost: 0.0654 USD
- Steps taken without a human: 56 (human steps: 0)

| Started | Incident | Kind | Outcome | Actions | Why |
|---|---|---|---|---|---|
| 13:38 | inc-20261130-133836-service_down-1 | service_down | resolved | rollback_config | 3/3 probes healthy |
| 13:39 | inc-20261130-133911-disk_high-2 | disk_high | resolved | quarantine_path | all below 90%: {'/srv/data': 12.5} |
| 13:39 | inc-20261130-133951-cpu_high-3 | cpu_high | resolved | pause_job | 5 probes over 30 s: cpu 7.6% (limit 85%) |
| 13:42 | inc-20261130-134251-memory_high-4 | memory_high | escalated | - | LLM unavailable: API unreachable: APIConnectionError |
| 13:44 | inc-20261130-134441-disk_high-5 | disk_high | escalated | - | LLM unavailable: API unreachable: APIConnectionError |
| 13:45 | inc-20261130-134536-cpu_high-6 | cpu_high | escalated | - | LLM unavailable: API unreachable: APIConnectionError |

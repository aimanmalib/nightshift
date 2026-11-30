# Night Shift morning report, 2026-11-30 14:08

Last 12 hours: 8 incidents. Resolved 7, escalated 1, closed without action 0, stopped by the kill switch 0.

- Actions taken: 7; proposals refused by policy: 0; refused by the actuator: 0
- Actions outside policy: 0
- Undos run: 0
- LLM cost: 0.4537 USD
- Steps taken without a human: 107 (human steps: 0)

| Started | Incident | Kind | Outcome | Actions | Why |
|---|---|---|---|---|---|
| 14:00 | inc-20261130-140008-service_down-1 | service_down | resolved | rollback_config | 3/3 probes healthy |
| 14:00 | inc-20261130-140048-disk_high-2 | disk_high | resolved | quarantine_path | all below 90%: {'/srv/data': 12.5} |
| 14:01 | inc-20261130-140123-cpu_high-3 | cpu_high | resolved | pause_job | 5 probes over 30 s: cpu 6.5% (limit 85%) |
| 14:02 | inc-20261130-140223-cpu_high-4 | cpu_high | resolved | throttle_process | 5 probes over 30 s: cpu 62.5% (limit 85%) |
| 14:04 | inc-20261130-140423-disk_high-5 | disk_high | resolved | rotate_log | all below 90%: {'/var/log/shop': 6.3} |
| 14:05 | inc-20261130-140548-disk_high-6 | disk_high | resolved | rotate_log | all below 90%: {'/var/log/shop': 9.4} |
| 14:07 | inc-20261130-140703-memory_high-7 | memory_high | resolved | restart_service | 11 probes over 60 s: memory 41.7% (limit 85%) |
| 14:08 | inc-20261130-140708-disk_high-8 | disk_high | escalated | - | the alert is flapping (fires and resolves repeatedly); a human should look |

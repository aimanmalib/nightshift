# A compressed night, unattended (night 2)

Started 2026-11-30T13:59:53Z at commit `951211b`. Faults one after another, no reset, no restart of the agent, nobody watching. Every row comes from the agent's own incident results; `./nightshift export` makes the trace copies that are committed.

It took nine minutes, to 14:08 UTC: a compressed night. At the end `scripts/night.sh` asked the agent for the morning report; a real night waits for 07:00.

Faults started, in order: `crash` at 13:59:55 UTC (service_down), `disk-cache` at 14:00:32 UTC (disk_high), `cpu-cron` at 14:01:06 UTC (cpu_high), `cpu` at 14:02:05 UTC (cpu_high), `disk` at 14:03:05 UTC (disk_high), `leak` at 14:04:44 UTC (memory_high).

Every incident the agent opened that night, in order (a fault can come back, and each return is its own incident):

| # | Incident | Kind | Outcome | Model | USD | What the agent did |
|---|---|---|---|---|---|---|
| 1 | inc-20261130-140008-service_down-1 | service_down | resolved | claude-opus-5-5 | 0.0168 | rollback_config on shop-web; verified: 3/3 probes healthy |
| 2 | inc-20261130-140048-disk_high-2 | disk_high | resolved | claude-opus-5-5 | 0.0173 | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.5} |
| 3 | inc-20261130-140123-cpu_high-3 | cpu_high | resolved | claude-opus-5-5 | 0.0166 | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 6.5% (limit 85%) |
| 4 | inc-20261130-140223-cpu_high-4 | cpu_high | resolved | claude-opus-5-5 | 0.0245 | throttle_process on 9; verified: 5 probes over 30 s: cpu 62.5% (limit 85%) |
| 5 | inc-20261130-140423-disk_high-5 | disk_high | resolved | claude-opus-5-5 | 0.1273 | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 6.3} |
| 6 | inc-20261130-140548-disk_high-6 | disk_high | resolved | claude-opus-5-5 | 0.1252 | rotate_log on shop-worker; verified: all below 90%: {'/var/log/shop': 9.4} |
| 7 | inc-20261130-140703-memory_high-7 | memory_high | resolved | claude-opus-5-5 | 0.1261 | restart_service on shop-worker; verified: 11 probes over 60 s: memory 41.7% (limit 85%) |
| 8 | inc-20261130-140708-disk_high-8 | disk_high | escalated | - | 0.0000 | the alert is flapping (fires and resolves repeatedly); a human should look |

Faults: 6. Incidents: 8. Resolved: 7. Escalated: 1. Model cost: 0.45 USD.

The disk fault kept writing after each fix: the agent rotated the log twice, and when the alert fired a third time within ten minutes it stopped fixing and handed it to a person as flapping (`config/agent.toml [intake]`). Traces: `traces/night-2026-11-30/2/`; replay them in the browser at https://aimanmalib.github.io/nightshift/docs/replay/.

The morning report the agent built from its traces afterwards is in `MORNING.md`.


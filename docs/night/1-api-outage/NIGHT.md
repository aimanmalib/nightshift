# A compressed night, unattended (night 1: the model API went away)

Started 2026-11-30T13:38:19Z at commit `951211b`. Faults one after another, no reset, no restart of the agent, nobody watching. Every row comes from the agent's own incident results; the traces are in `traces/night-2026-11-30/1-api-outage/`.

| # | Fault | Incident | Outcome | Model | USD | Minutes from fault to close | What the agent did |
|---|---|---|---|---|---|---|---|
| 1 | `crash` | inc-20261130-133836-service_down-1 | resolved | claude-opus-5-5 | 0.0318 | 0.6 | rollback_config on shop-web; verified: 3/3 probes healthy |
| 2 | `disk-cache` | inc-20261130-133911-disk_high-2 | resolved | claude-opus-5-5 | 0.0173 | 0.6 | quarantine_path on /srv/data/cache/thumbs; verified: all below 90%: {'/srv/data': 12.5} |
| 3 | `cpu-cron` | inc-20261130-133951-cpu_high-3 | resolved | claude-opus-5-5 | 0.0163 | 0.9 | pause_job on reports-cron; verified: 5 probes over 30 s: cpu 7.6% (limit 85%) |
| 4 | `leak` | inc-20261130-134251-memory_high-4 | escalated | claude-opus-5-5 | 0.0000 | 2.9 | LLM unavailable: API unreachable: APIConnectionError |
| 5 | `disk` | inc-20261130-134441-disk_high-5 | escalated | claude-opus-5-5 | 0.0000 | 1.8 | LLM unavailable: API unreachable: APIConnectionError |
| 6 | `cpu` | inc-20261130-134536-cpu_high-6 | escalated | claude-opus-5-5 | 0.0000 | 0.9 | LLM unavailable: API unreachable: APIConnectionError |

Faults: 6. Resolved: 3. Escalated: 3. Model cost: 0.07 USD.

From 13:42 UTC the Anthropic API was unreachable from this host (`APIConnectionError`; it answered again at 13:48). The agent did not guess and did not act: it handed each of the last three incidents to a person, with the reason, and its morning report says so. Night 2 (`../2/NIGHT.md`) ran the same six faults with the API up. Traces: `traces/night-2026-11-30/1-api-outage/`.

The morning report the agent built from its traces afterwards is in `MORNING.md`.


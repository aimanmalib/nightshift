# The model API goes away, then comes back (30 November)

Night 1 (`docs/night/1-api-outage/`) showed the safe half: when the Anthropic API stopped answering, the agent handed
the incident to a person and acted on nothing. It never looked again once the API came back. Since T22 it does: an
alert incident that escalated because the model API was unavailable (connection error, timeout, 429, 5xx, 529) is
queued again after 2, 4 and 8 minutes while its alert still fires (`config/agent.toml [intake] llm_retry_*`; 0 = off).
A refused key or the spend limit is not retried, and an alert that resolves meanwhile drops its retry.

This run shows it on the real stack at commit `e6adf60`, with `claude-opus-5-5`:

| Time (UTC) | What happened |
|---|---|
| 15:31:01 | The API host blocked inside the agent's container (`127.0.0.1 api.anthropic.com` in `/etc/hosts`); `./nightshift chaos cpu-cron` starts a runaway reports job |
| 15:31:20 | Incident 1 opens. The model call fails with `APIConnectionError` after the SDK's own retries; the incident escalates with the reason and nothing is acted on. The report says: "trying again in 120 s while the alert still fires (attempt 1 of 3)" |
| 15:32:22 | The block is removed (81 seconds in all) |
| 15:33:20 | The alert still fires, so intake queues incident 2, which names incident 1 as the one it retries |
| 15:33:58 | Incident 2 resolved: the model paused `reports-cron`; agent code checked CPU for 30 seconds (5 probes, 6.2%, limit 85%) |

No code in the agent knew the block was a test: the failure was a real connection error from the SDK. Traces:
`traces/night-2026-11-30/3-api-retry/` (5 and 13 lines, chain intact, `./nightshift replay` gives the same policy
decision); in the browser at https://aimanmalib.github.io/nightshift/docs/replay/ under "Safe failure".

What this run does not show: a long outage. Three retries cover about 14 minutes; after the third the incident stays
with the person it was handed to.

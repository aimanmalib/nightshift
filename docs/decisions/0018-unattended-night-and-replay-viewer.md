# 0018: An unattended night, and recorded runs anyone can open

Date: 30 November 2026. Status: accepted.

## Context

Every eval run resets the box and restarts the agent, so it measures one incident at a time. The first prize is
described as "the agent we would actually leave running", and a night is several things going wrong in a row on a box
that keeps the earlier fixes. Separately, a judge who does not run Docker could read our traces only as raw JSON Lines.

## Decision

- `scripts/night.sh` starts the faults one after another on the running sandbox: each starts once the previous incident
  of its own alert kind has closed and the watchdog is quiet; nothing is reset and the agent is not restarted. When a
  fault comes back (a leak after a restart), that is another incident, and the night's table lists every incident the
  agent opened, not one per fault. The agent's own morning report closes the night.
- `docs/replay/` is one static HTML file with no library: it fetches committed traces, draws them as a timeline and
  recomputes the SHA-256 link of every line with the browser's own crypto, the same rule as `nightshift_agent/trace.py`.
  GitHub Pages serves it from the repository root (`.nojekyll` so `.jsonl` files are served as they are).

## Consequences

- Two nights are kept. In night 1 the Anthropic API stopped answering after three fixes and the agent escalated the
  rest without acting; night 2 ran with the API up.
- The first version of `night.sh` paired each fault with the first incident that closed after it; a returning leak
  made it pair the wrong ones. It now waits for an incident of the fault's own kind and reports every incident.
- The viewer shows what a trace holds; replaying policy decisions still needs `./nightshift replay`.

## Seen afterwards

ADR 0019: the night took nine minutes, so README and RESULTS call it a compressed night, and its two disk fixes
(rows 5 and 6) were relief, not a cure: the fault kept writing and the alert came back.

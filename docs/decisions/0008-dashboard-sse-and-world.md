# 0008: Dashboard served by the agent, one SSE snapshot stream, the box drawn in SVG

Date: 2026-11-29. Status: accepted.

## Context

PRD 4.9 asks for a live dashboard (FastAPI + SSE + plain HTML/JS, no build step) with a running/stopped bar, model,
cost today, the active incident as a timeline, and pages for incidents, morning report, traps, eval and replay. The PRD
does not say how the page gets its data or how the box is shown.

## Decision

- The agent's FastAPI app serves the page (`/`, `/static/*`) and two read routes: `GET /api/state` (one JSON
  snapshot) and `GET /api/events` (SSE). The stream rebuilds the snapshot every `sse_every_s` and sends it only when it
  changed, with a keep-alive comment every `heartbeat_s`. One snapshot shape for both routes keeps the page simple: it
  renders whatever arrives.
- The timeline is read from the incident's hash-chained trace file (the same file `verify-trace` checks), reduced
  server-side to the fields a line shows (`nightshift_agent/web.py compact`), with long text cut at `text_max`.
- Box state comes from the watchdog's last sample through the typed `get_metrics` actuator read; the dashboard gets
  no new access to the box.
- The stop buttons call the existing `POST /stop` (`undo` true or false). There is still no resume route.
- The box is drawn as an SVG scene built in `web/app.js` from the snapshot (rack slots per service, three gauges,
  clock). No canvas, no images to fetch.

## Consequences

- The dashboard has no login and is bound to `127.0.0.1` by compose (PRD 3, out of scope).
- Polling the trace file and one actuator read per second per open page is cheap for one operator; many open tabs
  would multiply actuator reads. Undo: cache the snapshot for `sse_every_s` across clients.
- Screenshots come from a real run (`scripts/shots.py` against `./nightshift up`), not from fixtures.

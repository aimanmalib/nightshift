# Dashboard design

The dashboard is the night operator's console for one small server. It answers three questions at a glance, in this
order: is the agent running or stopped, what is the box doing, and what has the agent done about it. Everything else
is one click away. It runs on `127.0.0.1` only, with no build step (`web/index.html`, `web/app.js`, `web/styles.css`).

## Mode and mood

Operate mode: a dark console read at 3 a.m. in a dim room, so the page is dark and quiet, and the only loud colour is
the stop button and real alarms. The one identity element is the box itself, drawn live in SVG: a small rack under a
night sky, one lit slot per service, three gauges (CPU, memory, worst disk) and the box clock. Stars twinkle slowly;
a down service blinks. Nothing else moves except new timeline lines arriving.

## Tokens (`web/styles.css` `:root`)

| Token | Value | Use |
|---|---|---|
| `--night` | `#0b1010` | page |
| `--night-2` | `#111818` | panels (status bar, world) |
| `--night-3` | `#18201f` | rack, inputs, current nav item |
| `--line` | `#282c2c` | borders |
| `--text` | `#fafafa` | text |
| `--muted` | `#a3adab` | secondary text (7.9:1 on `--night`) |
| `--accent` | `#ff2f00` | the only accent: "Stop now", alarms, refused or failed steps |
| `--accent-soft` | `#2d140e` | stopped status bar, alert rows |
| `--ok` | `#6fd6a8` | running, passed, allowed (always next to a word) |
| `--warn` | `#f0b75a` | escalated, alert seen, action taken (always next to a word) |
| `--u` | `8px` | spacing unit |
| `--r` | `6px` | radius |

Type: Figtree for all interface text; Geist Mono only for data (ids, timestamps, arguments, costs, gauge values).
Both are self-hosted in `web/fonts/` (SIL Open Font License). Sizes: 12 small, 16 body, 18 brand, 22 page titles,
26 run state.

## Rules

- Status is colour and a word, never colour alone ("Running", "Stopped", "Escalated").
- Labels are sentence case ("Stop now", "Stop and undo"); no capitals as decoration.
- Text from the agent is set with `textContent` only. Trace lines carry alert and mail text that can be hostile.
- No `backdrop-filter`, no blur, no glass; the header is flat (WebKit crash trap).
- Flat panels with one border; no cards inside cards; no shadows.
- Every UI string lives in `web/i18n/en.json` and `web/i18n/ms.json` (same keys; a unit test checks).
- Values the operator may change (refresh rate, timeline length, text cut-off) live in `config/agent.toml [web]`.
- Checked with `scripts/shots.py`: Chromium 1440 px, WebKit iPhone 13 and WebKit 320 px; no horizontal overflow
  after scrolling. Screens are kept in `docs/screens/`.

## Known gaps

- At 320 px the SVG world scales down and its small labels get hard to read; the same numbers are in the alert list
  and the status bar.
- The Traps and Eval pages say where their results live (Markdown files in the repo) instead of drawing tables;
  Replay opens a recorded timeline by incident id.

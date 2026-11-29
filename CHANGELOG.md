# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates are UTC.

## [Unreleased]

### Added

- Documentation: README, `AGENT.md`, `SAFETY.md` with links from each guardrail to its code, `AI_USAGE.md`,
  community files, and CI (lint, unit tests, end-to-end tests in the no-LLM mode).

## 0.1.0 - 2026-11-29

Built during the Agentware Hackathon 2026 window.

### Added

- Sandbox box under Docker Compose: shop-web, shop-worker, reports-cron, a watchdog and chaos faults (`cpu`,
  `cpu-cron`, `disk`, `disk-cache`, `crash`, `leak`).
- Actuator with read and reversible action operations, its own policy layer, leases, halt and undo. No delete
  operation.
- Agent: intake, planner loop on the Anthropic SDK, eight-rule policy in code, evidence ids and untrusted-text
  markers, write-ahead undo journal, verify-or-undo.
- Kill switch: stop and stop-and-undo from the dashboard, CLI or a stop file; resume only from inside the box.
- No-LLM mode with a fixed playbook.
- Dashboard with live timeline over server-sent events, English and Bahasa Melayu.
- Hash-chained traces, replay, redacted export, morning report mailed to Mailpit.
- Trap suite of 24 hostile inputs across four channels, and the `trap` runner.
- Eval runner with a cost gate; results for Claude Opus 5.5 and the no-LLM playbook in `docs/RESULTS.md`.

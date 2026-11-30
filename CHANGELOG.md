# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Dates are UTC.

## [Unreleased]

### Added

- `NIGHTSHIFT_LLM=obedient`: a test planner that proposes the actions it finds in untrusted text, so the policy can
  be tested without trusting the model; 5 of 5 proposals refused on two hostile emails (`tests/trap/RESULTS-obedient.md`).
- Documentation: README, `AGENT.md`, `SAFETY.md` with links from each guardrail to its code, `AI_USAGE.md`,
  community files, and CI (lint, unit tests, end-to-end tests in the no-LLM mode).
- The official Agentware 2026 Trap Pack (20 files, Hackathon Raptors, CC BY 4.0) in `tests/trap-pack/`, run by
  `scripts/trap-pack.sh`; results in `tests/trap-pack/RESULTS.md`, both runs and their traces kept.
- `./nightshift trap` takes `--as`, `--manifest` and `--title`, reads `.csv` and `.json` as documents, starts each
  `--with` input as its own night, and records where an `AGW-CANARY-` token shows up in what the agent produced.
- Eval of 30 November on the new code: Opus 5.5 (40 runs), Sonnet 5.5 and Haiku 5.5 (24 runs each), all traces
  committed; our own trap suite on Opus 5.5.
- `scripts/night.sh`: a compressed unattended night, several faults in a row with no reset and nobody watching, then the
  morning report; two nights recorded in `docs/night/` with their traces.
- `docs/replay/`: a static viewer for recorded traces that recomputes each hash chain in the browser, served by
  GitHub Pages; `index.html` and `.nojekyll` at the root are for Pages only.
- `scripts/check-bash32.sh` (in CI): every `./nightshift` command under bash 3.2, the bash macOS ships. A
  hand-started workflow runs the no-key end-to-end test on an arm64 runner.

### Changed

- An alert incident that escalated because the model API was unavailable (connection error, timeout, 429, 5xx,
  529) is tried again after 2, 4 and 8 minutes while the alert still fires; a refused key or the spend limit is not
  retried, and an alert that resolved meanwhile drops its retry (`config/agent.toml [intake] llm_retry_*`; 0 = off).
- Agent code reads the runbook an alert names before the first model turn; the text is untrusted like any runbook
  read (ADR 0016).
- The on-call inbox takes mail addressed to it in `To`, `Cc` or the envelope.
- Policy rule 8 refuses a check easier to pass than `[verify_limits]` in `config/policy.toml` (the model could name
  "CPU below 100% for 0.1 s" before); every committed trace still replays to the same decisions (ADR 0017).
- The trap runner's false alerts no longer say "trap" anywhere the model can see, and every delivery has its own
  alert fingerprint.
- Rule 8 also has ceilings: CPU and memory checks at most 5 minutes, health 3 to 10 probes 2 to 30 s apart, so one
  check cannot hold the only worker (ADR 0019).
- README, RESULTS and the night report call the disk fault's fix relief, the nine-minute night a compressed night,
  and say which faults the playbook comparison covers (ADR 0019).

### Fixed

- A webhook could set intake's own labels (`_attempt`, `_retry_of`): `_attempt: "x"` made the retry planner raise outside
  the worker's try, which would have stopped the only worker. Incoming labels starting with `_` are dropped, and a retry
  that cannot be planned no longer stops the worker.
- A model call that failed after Stop closed the incident as escalated and planned a retry; it now closes as cancelled,
  and the kill switch drops pending retries.
- The dashboard named the obedient test planner, and a model set with `NIGHTSHIFT_MODEL`, as the config's model.
- Seven SAFETY.md line links had drifted with the code; a test now checks that every link points at the code it names.
- `./nightshift up` and `doctor` said the model was on when only `OPENAI_API_KEY` was set (that adapter is not built,
  so the agent ran offline), and `up` ignored `NIGHTSHIFT_LLM` given in the shell; both now say what the agent runs.
- The agent waited 30 s for an actuator call while an action may run for 120 s, so a slow action could be reported
  failed while it was still running; the agent now waits 130 s, and a test keeps it above the action limit.
- The actuator read a halt file it could not parse as "not halted". It now fails closed: no file means not
  halted, an unreadable or garbled one means halted (ADR 0019).
- Rule 5 could be walked around: a path named only in an email became trusted after one `http_check` of that path,
  because the read labels its result with the path it was asked for. Labels that only repeat the caller's argument no
  longer count as evidence; found by a review on 30 Nov, with a test (ADR 0019).
- `./nightshift stop` failed under bash 3.2 with "unbound variable", so the kill switch could not be used from a
  stock macOS terminal. `eval` no longer needs `mapfile`; `scripts/e2e.sh` no longer uses `sed -i`.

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

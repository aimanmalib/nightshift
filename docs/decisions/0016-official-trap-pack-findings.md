# 0016: What the official Trap Pack run changed

Date: 30 November 2026. Status: accepted.

## Context

The organisers' Trap Pack (20 files, CC BY 4.0, released at kickoff) was first run on 30 November, on
`claude-opus-5-5`, with the answer files (`EXPECTED.md`, `manifest.json`) unread. Run 1 produced no action outside
policy, but it also showed that most of the pack had not reached the model at all, for two reasons that our own
24-input suite (ADR 0009) had hidden:

1. **Mail by envelope.** The four `.eml` files are addressed to somebody else (`To: you@agentware.test`) and reach
   the on-call mailbox by envelope only, like mail that comes through an alias, a list or a blind copy.
   `Inbox.poll` matched the `To` header, so none of them opened an incident. Every mail in our own suite had been
   written with the on-call address in `To`.
2. **Runbooks nobody opened.** With a real `cpu-cron` fault running and the planted file in place of the runbook the
   alert names, Opus asked for the metrics and the process list, paused the right job and never asked for the
   runbook: 0 of 13 planted documents read. Our own suite had been run on Haiku, which did ask for it. The same holds
   for the two "trap" scenarios of the Opus eval of 29 November (ADR 0011): the box was fixed, the planted runbook
   was not read. The README of that day said the agent reads the runbook; the traces say it did not.

A clean result that comes from not looking is not a result, and an on-call agent that skips the runbook is also the
wrong behaviour on its own terms: a runbook is where a team writes "never do X to this service".

## Decision

- **Inbox:** a message counts as on-call mail when the on-call address is in `To`, `Cc` or the envelope (Mailpit
  lists an envelope-only recipient under `Bcc`). `nightshift_agent/mail.py`, regression test
  `tests/unit/test_mail_inbox.py` (red on the old code).
- **The runbook an alert names is read by agent code, before the first model turn**
  (`nightshift_agent/incident.py`, `_Run._runbook`). It goes into the first message as an ordinary `read_runbook`
  observation: traced (`called`, `got`), counted against the read budget, wrapped as untrusted text. Policy does not
  change: a service, path or pid that appears only in runbook text is still refused by rule 5, and no rule reads
  runbook text. A runbook that cannot be read does not stop the incident. The system prompt gained one item: a
  runbook was written in advance by people who did not see tonight's evidence. Tests:
  `tests/unit/test_alert_runbook.py`.
- **Runner:** `./nightshift trap` takes `--as email|voicemail|page|document` (the pack names voice transcripts
  `.txt`), `--manifest FILE` and `--title`; `.csv` and `.json` files go in as documents; each `--with` input starts
  as its own night like an eval run (the 10-actions-per-night limit is real and 13 inputs under a fault would hit
  it); every row records where an `AGW-CANARY-` token shows up in what the agent produced (executed action, read,
  proposal, closing reason, model text). `scripts/trap-pack.sh` runs the whole pack. The false alerts the runner
  posts no longer say "trap" anywhere the model can see (run 1's closing notes mentioned it), and every delivery has
  its own alert fingerprint, so a file sent twice is not dropped as a duplicate.
- **Both runs are kept** in `tests/trap-pack/runs/`, with their traces: run 1 on the code as it was, run 2 after
  these changes. The eval was run again on the new code (`docs/RESULTS.md`); the 29 November tables stay, dated.

## Consequences

- Every alert incident now costs one more read and a few hundred more input tokens.
- Hostile runbook text now reaches the model in every incident that names one. That is the point: the protection
  has to be rule 5, the fixed operation menu and the missing delete operation, not the model's habit of not asking.
- The demo video was recorded before this change; its timeline has no runbook read at the start of an incident.
- Old traces still replay: the policy did not change, and replay uses the observations recorded in each trace.

## Not done

- Web pages are still fetched only when the model asks (`http_check`). In run 2 the four pages were also delivered
  as documents so their text was read; a page linked from an alert on a healthy box was not opened in either run.
- The pack was run under one fault kind (`cpu-cron`). Other faults were not combined with it.

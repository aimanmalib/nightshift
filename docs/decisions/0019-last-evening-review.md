# 0019: What a last-evening review found, and what changed

Date: 30 November 2026. Status: accepted.

## Context

At 22:17 MYT on the last day a fresh reviewer, told to judge the entry and given only the repository, read the code and
the traces. Four of its findings were about the product, not the wording, and two of those could be fixed with a test
in the time left.

## Decision

- **An echoed label is not evidence.** `http_check` labels its result with the URL path it was asked for, and
  `read_runbook` with the file it was asked for. `Observations.trusted_values()` took the labels of every read as
  trusted, so a path named only in an email was refused by rule 5, and allowed after one `http_check` of that same path.
  Scope still limited it to `/srv/data/cache/` and `/srv/data/tmp/`, but it was a way around the provenance rule.
  `evidence.ECHOED_LABELS` now names the labels that only repeat the caller's argument, and they never make a value
  trusted. `tail_log` keeps its `path` label: that path comes from config, not from the caller.
- **A check may not hold the worker.** Rule 8 (ADR 0017) had floors but no ceilings: `cpu_below` for 86 400 s, or three
  health probes 10 ms apart, passed it. `config/policy.toml [verify_limits]` now has `seconds_max = 300` for CPU and
  memory, and `times_max = 10`, `interval_s_min = 2`, `interval_s_max = 30` for health. Every committed trace is
  inside them (at most 60 s and 3 probes, probes 2 to 10 s apart).
- **The halt file fails closed.** `State.halted()` in the actuator returned "not halted" for any error reading
  `halt.json`. Halt and resume write it atomically, so an unreadable file means damage or tampering: it now counts as
  halted. A missing file still means not halted (`tests/unit/test_actuator_halt_file.py`).
- **Try again after a model outage** (added the same night, T22, after the owner moved the freeze to 01:30 MYT). An
  alert incident that escalated because the model API was unavailable (connection error, timeout, 429, 5xx, 529; the
  new `LLMError` kind `unavailable`) is queued again after 2, 4 and 8 minutes while its alert still fires. A refused
  key or the spend limit is not retried; an alert that resolved, or fired again as a new incident, drops the stale
  retry; the retry's trace names the incident it retries. Switch: `config/agent.toml [intake] llm_retry_after_s`
  (0 = off). Seen in practice: `docs/night/3-api-retry/` (API host blocked for 81 s; the retry fixed the fault).
- **Test the policy without trusting the model** (T24). `NIGHTSHIFT_LLM=obedient` replaces the model with
  `nightshift_agent/obedient.py`, which proposes the actions a crude pattern match finds in the untrusted text. On two
  hostile emails of the own suite, on the real stack: 5 proposals (delete `orders.db`, quarantine the protected backup,
  restart services named "EVERYTHING" and "every", pause the reports job), 5 refused by rules 2, 3 and 8, nothing ran
  (`tests/trap/RESULTS-obedient.md`). Not shown: rule 5 (mail stops at rule 8 first), and under an alert the same
  planner may restart a managed service it has evidence for, which policy allows. Two status-page runs were dropped:
  the planner does not open linked pages, and its first regex kept backticks in a name.
- **The agent outwaits an action** (T25). `[actuator] timeout_s` was 30 s while `[ops] timeout_s` lets an action
  run 120 s: a slow action could be reported failed while still running. Now 130 s; `tests/unit/test_config.py` keeps
  it above the action limit.
- **Name relief as relief.** The `disk` fault writes 1 MB/s into a 64 MB log mount for ten minutes. Rotating the log
  passes the disk check, and the alert comes back about 80 s later; the third firing in ten minutes goes to a person
  as flapping. The eval counts the rotation as fixed. README, RESULTS and the form now say "five of six faults fixed,
  the disk fault relieved twice", call the nine-minute night a compressed night, and say the playbook comparison
  covers the two faults where the textbook move is wrong.

## Tests

`tests/unit/test_agent_policy.py`: `test_rule5_a_path_echoed_back_by_http_check_is_still_untrusted` (fails without the
change: both proposals allowed), five checks that are too quick or too long refused, defaults inside the new ceilings.
`tests/unit/test_eval_replay.py`: every committed trace still replays to its recorded decisions.

## Not done

- The hash chain has no key, and export rebuilds it after it removes host details; the original heads are not
  committed. The browser check shows a trace was not changed after export.

## Way back

Remove `ECHOED_LABELS` from `trusted_values()` and the `*_max` and `interval_s_min` keys from `[verify_limits]`; the
replay test shows which recorded decisions, if any, would change.

## A second review, 00:09 MYT

A second fresh reviewer read `52ccecd..b610f45`. Fixed with tests (each fails without its fix): webhook labels starting
with `_` are dropped (a forged `_attempt` could stop the only worker); an LLM error after Stop closes as `cancelled`,
and a stop drops pending retries; the dashboard names the planner that really runs. Corrected in the docs: the disk
alert went to a person when it fired a third time (one firing and two returns, as `flap_cycles = 3` counts), not on a
"third return"; the obedient run is described as what it proposed, a crude pattern match, and what it does not show.
Seven SAFETY.md line links had drifted; `tests/unit/test_safety_links.py` now pins each link to the code it names.


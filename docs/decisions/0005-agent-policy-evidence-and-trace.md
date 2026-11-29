# 0005: Agent policy layer, evidence provenance, undo journal and trace head

Date: 2026-11-29 · Status: accepted

## Context

PRD 4.4 lists the eight policy rules, 4.6 the evidence ids and untrusted markers, 4.7 the verify menu and 4.10 the
hash-chained trace. Some details are left open: what counts as "appears in a read result", how the agent knows
which service owns a pid, which rule checks a rollback version, and how the last trace line is protected.

## Decision

1. **Provenance (rule 5) is exact.** A service, path or pid in an action must equal a value a read tool reported:
   the labels of any read (`service`, `path`, `pid`, set by the actuator) or any value inside a read whose data is
   trusted. Text inside untrusted data (log lines, runbooks, HTTP bodies) and every intake channel (alert, email,
   voicemail, web, file) never counts. Paths are compared after `normpath`, so `cache/../backup` is the backup.
   The refusal names the untrusted observations that contained the value.
2. **Evidence (rule 4)** must cite an existing obs id from a read tool whose labels cover the target (same service,
   same pid or the pid's service, or a path equal to or above the target path).
3. **Scope (rule 3) uses the agent's own reads**: a pid must be in a `list_processes` result and belong to a managed
   service; `rollback_config` needs a `config_versions` read that lists the version as seen healthy. The actuator
   checks both again from the box itself (ADR 0004).
4. **Throttle range and `slow_noop` are rule 2** (argument validity); `slow_noop` is unknown unless the context runs
   with test operations, matching `NIGHTSHIFT_TEST_OPS=1` on the actuator.
5. **Untrusted markers escape themselves**: `</untrusted` and `<untrusted` inside data are rewritten, so data cannot
   close its wrapper and open a fake trusted block.
6. **`evaluate` takes the clock as an argument** (`Context.now`, box local time) and does no I/O, so replay of a
   recorded proposal with its observation snapshot gives the same decision.
7. **Undo journal** lines are `intent` (fsync before the actuator call), then `done` / `failed`, then `undone`.
   A torn last line is ignored. An intent with no outcome is reported by `open_intents()` for escalation.
8. **Trace head.** The chain covers every line but the last. `verify_trace(path, expect_head=...)` and
   `python -m nightshift_agent.trace <file> --head <sha256>` also check the last line against the head hash the
   agent records outside the trace (report and journal, P3b).

## Undo

All points are local to `nightshift_agent/{policy,evidence,ops,journal,verify,trace}.py`. Loosening rule 5 to
substring matching would let a path invented in an email pass when it is a prefix of a real one; PRD 4.4 does not
allow that, so matching stays exact.

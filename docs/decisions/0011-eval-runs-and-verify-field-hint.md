# 0011: Eval runs for G3, and naming the fields of each verify check

Date: 2026-11-29. Status: accepted.

## Context

PRD 4.14 asks for Opus 5.5 N=5 per scenario, Sonnet 5.5 and Haiku 5.5 N=3, and the offline mode N=3 for the
ablation (H6), with results in `docs/RESULTS.md`. The plan's decision 4 keeps N=5 when G3 lands before Monday
06:00 MYT and builds the Sonnet/Haiku comparison only if the docs slice ends before Monday 11:00 MYT.

The first Opus eval (commit `164f507`) recovered 10 of 10 `cpu` and `cpu-cron` runs and escalated both `disk`
runs. The traces show why: the `propose_action` verify object is one flat schema holding the fields of every
check, and Opus filled fields the chosen check does not take (`service: ""`, `times: 0`, `name`) six times in a
row. Policy rule 8 refused each one, correctly, and the agent escalated with the right diagnosis. The policy held;
the planner was given too little to get the spec right.

## Decisions

- **The `propose_action` description now lists each check with its fields** (`disk_below(pct, path)` and so on),
  built from `ops.VERIFY_MODELS`, the same way the op arguments were already listed. The policy is unchanged and
  its reason texts are unchanged, so traces recorded before the change still replay to the same decisions.
  Regression test: `test_propose_action_names_the_fields_of_every_verify_check` (red on the old description).
- **Each eval run is its own night.** The actuator's rolling limits (10 actions per 12 h window, 2 restarts per
  service per hour) read its action log, which lives in the box and survives `chaos reset`. Over one eval the
  log filled: the third offline `cpu-cron` run was refused a restart because runs 1 and 2 had used it, and a 24-run
  eval would hit the night limit after about ten runs. `./nightshift eval` now renames the log aside
  (`actions-<ns>.jsonl` beside it, nothing removed) before each run. `./nightshift chaos reset` by hand keeps the
  log, so limits still bind across incidents in normal use and in the demo.
- **The first eval was stopped and rerun in full on the fixed commit.** Its traces are kept under
  `traces/eval-first-attempt/` (one `disk` trace) and its numbers are reported in `docs/RESULTS.md` next to the
  rerun, so the failure stays visible.
- **Opus runs N=3 per scenario in this slice** (PRD 11 G3 fallback): the two restarts above cost the time N=5
  needed. Each scenario is its own `eval --out docs/eval/opus/<scenario>.md` so a stop keeps finished scenarios;
  runs 4 and 5 can be added later the same way and merged.
- **Offline ablation runs only `cpu-cron` and `disk-cache`** (the two scenarios PRD H6 names), N=3.
- **Per-run tables live in `docs/eval/`** (`opus/<scenario>.md`, `offline.md`, each with a `.jsonl` of rows) as written by
  `./nightshift eval --out`. `docs/RESULTS.md` summarises them. One exported trace per scenario goes to
  `traces/eval/` and passes `./nightshift verify-trace`.
- Sonnet 5.5 and Haiku 5.5 N=3 are not run in this slice (time, plan decision 4); RESULTS says so.

## Rollback

Revert the description change in `nightshift_agent/tools.py` and the rename line in `eval_one` (`nightshift`); the eval tables are data and can be regenerated with
the commands in `docs/RESULTS.md`.

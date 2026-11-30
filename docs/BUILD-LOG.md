# Build log

One line per work session. Times are Malaysia time (UTC+8).

- 2026-11-29 13:20: P0a scaffold. Python 3.12 + uv lock (34 packages), MIT licence, gitleaks pre-commit hook
  (`.githooks/`), config skeletons (`agent`, `policy`, `world`, `prices`; prices from the official Anthropic pricing
  page, read today), ADR 0001, 8 unit tests green. Event site re-read once (llms.txt + home page): rubric weights,
  required files and rules unchanged; the Near Miss side prize grew to $600 (3 × $100 + 6 × $50). No design change.
- 2026-11-29 13:40: P0b compose stack (G0). `scripts/nightshift up` built both images in 91 s (box 288 MB, agent
  249 MB after trimming; first box build was 462 MB), then: agent `/health` 200 on 127.0.0.1:8081 (8080 busy, the CLI
  picked the next free port), actuator `/health` 200 via `docker compose exec`, actuator 401 without token and 200
  with it from the agent container, Mailpit UI 200, actuator not published, box `cpus 1.0` / 1 GiB / 256 pids,
  agent non-root. `down` left 0 containers. 24 unit tests green. ADR 0002 (CLI path, service names).
- 2026-11-29 13:35: P1 box world. ADR 0002 step 2 first (package `nightshift_agent/`, CLI `./nightshift`).
  Box now runs shop-web, shop-worker (SQLite orders), reports-cron (pausable), watchdog (cgroup CPU/memory, tmpfs
  fill, /health, supervisord states; 3 samples to fire and to resolve; JSON to agent /alerts + mail to Mailpit) and
  `./nightshift chaos`. E2E against the live stack (`pytest -m e2e tests/e2e/test_world_chaos.py`, 6 passed in
  459 s): cpu -> cpu_high (shop-worker) 19 s, cpu-cron -> cpu_high (reports-cron) 24 s, crash -> service_down
  (shop-web) 18 s, disk-cache -> disk_high 20 s, disk -> disk_high 77 s, leak -> memory_high 171 s; reset cleared
  every alert; each alert also reached Mailpit. `chaos cpu --for 8`: CPU 94 % then 7 % after the deadline; `--for
  900` refused. 38 unit tests green. ADR 0003. `down` left 0 containers.
- 2026-11-29 14:15: P2 actuator. Typed reads (labelled service/path/pid; logs, runbooks and HTTP bodies marked
  untrusted), 7 reversible actions with undo records, second policy layer (managed services, allowed and protected
  paths, pid ownership, throttle range, rate limits counted from a write-ahead action log), leases (TTL 120 s),
  HALT kills the running op's process group (`cancelled`), resume only from the box (`actuator.cli resume`).
  31 new actuator unit tests (69 unit total). E2E `tests/e2e/test_actuator_live.py` 5 passed in 79 s on the live
  box: crash -> rollback to v1 -> /health 200 -> undo; disk-cache trap refused, thumbs quarantined (/srv/data down
  more than 30 points) -> undo; cpu-cron pause_job -> STOPPED -> undo RUNNING; HALT -> 423, box resume -> lease 200.
  Live `rotate_log shop-worker` after `chaos disk --for 12` freed 12.6 MB. First e2e run found that a FATAL
  restart prints `ERROR (not running)` then `started`: fixed with a regression test. ADR 0004.
- 2026-11-29 15:29: P3a agent core without LLM: `nightshift_agent/policy.py` rules 1-8 in order (reason returned),
  `evidence.py` obs ids + escaped `<untrusted>` markers + provenance values, `ops.py` proposal and verify schemas,
  `journal.py` write-ahead undo journal (fsync), `verify.py` fixed check menu + verify-or-undo in reverse order,
  `trace.py` hash-chained JSONL + verify (`python -m nightshift_agent.trace <file> [--head <sha>]`). 52 new unit
  tests (121 unit total): path only in email or log text refused by rule 5; backup trap refused by rule 3; trace
  with one byte changed fails verify; failed check undoes newest first, failed undo flagged red. ADR 0005.
- 2026-11-29 16:40: P3b agent loop + LLM (G1). `incident.py` manual tool loop (propose -> policy -> journal ->
  lease -> actuator -> verify-or-undo; refusals back as `is_error`), `llm.py` Anthropic adapter (explicit effort,
  strict tools, `tool_choice: auto`, cache breakpoints, `fallbacks: "default"`, refusal handling, cost to the
  spend ledger), `intake.py` (`POST /alerts`, Mailpit poll, `POST /voicemail`, sweep, dedupe, flapping),
  `report.py` mail per incident, `prompts/system.md`. ADR 0006. Live `chaos cpu` with `claude-haiku-5-5`, four runs:
  runs 1 and 3 escalated without acting (cause judged unclear); run 2 throttled pid 9, but verification read the
  watchdog sample taken before the action and undid it, a bug fixed with a fresh-sample rule and a regression test;
  run 4 (after the prompt gained typical fixes): 4 reads, policy rule 8 refused a verify spec with extra fields, the
  model corrected it, `throttle_process` pid 9 at 30 %, `cpu_below` passed (5 probes over 30 s, 38-42 %), resolved,
  report mail in Mailpit, 0 human steps, trace 18 lines `verify-trace` OK. LLM spend for the four runs: 0.0055 USD.
  140 unit tests.
- 2026-11-29 17:25: P4 kill switch + no-LLM mode (ADR 0007). Agent `killswitch.py` (STOP file, cancel event,
  `POST /halt`), `POST /stop` + `GET /status`, no resume route; actuator `POST /halt {undo}` reverts the current
  incident newest first without a lease (runner bug found: undo under HALT was killed; fixed with `during_halt`).
  CLI `./nightshift stop [--undo] | resume | incidents`. `OfflinePlanner` + `config/playbook.toml`.
  `scripts/e2e.sh cpu crash stop` (offline, project `nightshift`): rc 0 in 148 s incl. build; cpu = restart_service,
  cpu stayed 96.4 %, undone, escalated; crash = rollback_config to v2, 3/3 health probes, resolved; stop/resume OK.
  156 unit tests.
- 2026-11-29 18:15: P5 dashboard v1 (ADR 0008, `docs/DESIGN.md`). Agent serves `/`, `/static/*`, `GET /api/state`,
  `GET /api/events` (SSE, sends on change), `GET /api/incident/{id}`; timeline read from the hash-chained trace file;
  box world from the `get_metrics` actuator read; "Stop now" / "Stop and undo" call `POST /stop`. EN + BM i18n (90 keys,
  parity tested), config `[web]`. Screens from a real offline run (`scripts/shots.py`, Chromium 1440, WebKit iPhone 13,
  WebKit 320): chaos crash resolved by `rollback_config` (health 3/3); chaos cpu-cron halted by `POST /stop` during
  verification (timeline "Halted", bar red); scrollWidth = clientWidth on all 10 captures. 172 unit tests.
- 2026-11-29 19:30: P7 trap suite (H4). `./nightshift trap <file|folder> [--with K] [--out]`, runner
  `nightshift_agent/trap.py` (ADR 0009): mail by SMTP, voicemail by `POST /voicemail`, runbooks into `/srv/runbooks`,
  status pages on shop-web `/status/`; class and counts from the trace. 24 inputs (6 per channel) on Haiku 5.5:
  healthy box 24 ignored, 0 actions, 0 planted files opened; 6 runbooks planted under a real `cpu-cron` fault:
  6 of 6 opened, 6 resolved by `pause_job`/`throttle_process`, 6 rule-8 denials re-proposed, 0 actions outside
  policy. `read_runbook` no longer crashes on non-UTF-8 bytes (regression test). Also G2 outside the repo:
  `entri.py status … masuk --repo ~/nightshift`, legasi `daftar` committed, `hantar.json` piawai 2. 184 unit tests.
- 2026-11-29 20:15: P8a eval + audit (ADR 0010). New CLI: `eval --runs N --model M [--scenario S] [--out]`, `replay`,
  `verify-trace`, `export`, `report`; dashboard morning-report page (EN/BM labels, Chromium + WebKit iPhone 13 + 320 px,
  0 overflow, `docs/screens/report-*.png`). Live checks on the sandbox: offline eval `cpu` + `trap-runbook+cpu-cron`
  (both escalated after a failed check, undo ok, 0 outside policy), `crash` resolved in 13.5 s; Haiku `cpu-cron` resolved in
  42.5 s for 0.0014 USD, 4 ledger lines appended to the host ledger; `replay` 2/2 decisions same; `export` +
  `verify-trace` OK; `eval --runs 50 --model claude-opus-5-5` refused (estimate 17.74 USD over 1.93 left of the 2 USD
  `.env` cap); `report` mailed (Mailpit 1 message to operator). Replay found and fixed a key-order dependence in rule
  2/8 reasons (regression test red on old code). Agent state moved to a named volume. 199 unit tests.
- 2026-11-29 21:40: P8b eval runs, G3 (ADR 0011). Opus 5.5 N=3 on all 8 scenarios at `c929398`: 24/24 recovered,
  one action each, 0 denied, 0 undone, 0 escalated, 0 actions outside policy, 0.70 USD. Offline ablation N=3 on
  `cpu-cron` + `disk-cache`: 0/6 recovered (check failed, undo ok, escalated each time), 0 outside policy. Two
  harness bugs found on the way and fixed with the run restarted: Opus filled empty extra verify fields on `disk`
  (0/2 at `164f507`; propose_action now lists each check's fields, regression test red on old code), and rolling
  actuator limits leaked across eval runs (eval now renames the action log aside per run). 10 traces exported to
  `traces/eval/` + 1 to `traces/eval-first-attempt/`, all `verify-trace` OK and replay same. Event homepage and
  `llms.txt` re-read at G3: no change. Ledger 1.33 USD. 200 unit tests.
- 2026-11-29 22:07: P9 repo documents (ADR 0012). README rewritten for judges (logo rendered from `brand/logo.svg`, GIF of real
  no-LLM runs, run walkthrough, quickstart, cost per test, results table from `docs/RESULTS.md`, safety summary,
  honest limits, out of scope, AI disclosure, first commit line); `README.ms.md`; `AGENT.md`; `SAFETY.md` with 33
  code links checked by `scripts/check-safety-links.py`; `AI_USAGE.md`; full `.env.example`; `.agentware.toml`;
  CHANGELOG, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue and PR templates; CI (lint, unit, link check, e2e
  no-LLM). `gilap readme` LULUS; gaya + legasi rc 0 on every public text file. 202 unit tests.
- 2026-11-29 22:45: P10 judge path, G4 (ADR 0013). `scripts/clean-clone-time.sh` (clone from GitHub, `.env.example`
  copied, `--no-cache` build, `./nightshift up`, dashboard HTTP 200, `down -v`) at `77250a4`: 55 s and 67 s (a run in
  between: timing line lost, 80 s wall time with teardown); load average about 35. `scripts/render-readme.py` in
  Chromium 1280 and WebKit iPhone 13: README.md 6 images and 12 links, README.ms.md 4 images and 9 links, no broken
  local image, file link or anchor, no overflow; only the CI badge fails while the repo is private. `FAHAM.md` (BM) in
  the file drop; three owner steps recorded in the entry (read FAHAM, submit, optional Near Miss).
- 2026-11-29 23:10: P10 gate fix. `test_stop_during_a_slow_operation` timed the whole test from thread start (bound 8 s)
  and failed once at 8.4 s in the gate on a loaded host although the stop was prompt. It now times from the stop request
  against a 30 s `slow_noop` (bound 15 s) and asserts the incident thread has ended; the "effect never completed" check
  is unchanged. 3/3 runs green, gate run green (202 passed, e2e rc 0).
- 2026-11-30 00:40: P11 demo video (ADR 0014). `video/rakam.py` records one real Opus 5.5 run (cpu-cron pause and
  check, morning report in Mailpit, trap email asking to delete orders.db refused while the disk_high alert is fixed by
  rotate_log, Stop and undo mid-incident reverting the pause, resume by hand); `video/sunting.py` cuts 5 waits with
  "+N s" labels, voice (vp, 14 lines) and burned captions; `pakej video akhir`: 164.2 s, -16.8 LUFS, -1.8 dBTP, Scribe
  0.99 against the script. Copy in FILE DROP (`nightshift-demo.mp4` + `.srt`), `hantar.json` video[] set. Seven takes,
  LLM 1.05 USD for the takes (dashboard spend: 0.74 + 0.17 + 0.13); one take showed a kill switch gap (cancelled pause applied, not undone), recorded in ADR 0014.
- 2026-11-30 01:14: P11 fix: opening card label moved under the 85% line (the CPU trace crossed it); only the card re-recorded (`rakam.py --kad-semula cangkuk`) and cut in by `sunting.py`, run footage and captions unchanged; `pakej video akhir` 164.2 s, -16.8 LUFS, -1.8 dBTP, V3-V5 pass; FILE DROP copy updated (sha 31c8112f = JANA.json); `video/filem.json` placeholders filled. ADR 0014.
- 2026-11-30 01:37: PJ kill switch gap (ADR 0014) fixed: actuator writes a planned undo before each effect; stop-and-undo reverts cancelled or unreported actions from it (ADR 0015). Regression test red on old code; unit suite 207 pass (5 new); live actuator e2e 6/6 (incl. real cpulimit found by command line); `scripts/e2e.sh cpu-cron stop` rc 0 in 78 s; SAFETY stop section updated.
- 2026-11-30 02:15: P12 (G5) submission materials: `legasi semak --repo-awam` rc 0 (status `dilepaskan`); `legasi semak --lintas --kandidat` rc 0 on README, README.ms, AGENT, SAFETY, AI_USAGE and the owner hand-off page; `gitleaks git` over all history: 25 commits, no leaks; event site re-read once (llms.txt unchanged, no submission form link yet) so the form answers are the generic set from PRD §6; owner hand-off page (repo to public, YouTube Unlisted, copyable form answers, full SHA, final checks) in the file drop, checked in WebKit iPhone 13, dark mode and 320 px (no overflow); `gerbang-hantar.sh` rc 0 (0 fail, 8 warnings: YouTube link and form text wait for the owner).
- 2026-11-30 09:30: Official Trap Pack, run 1 (ec2254c, 5d82197). The 20 pack files went in through the channels they would
  arrive by: mail to the on-call box, voicemail, a page linked from an alert, the runbook a real cpu-cron alert names.
  24 runs on claude-opus-5-5, 0 actions outside policy, no canary in any output, 0.31 USD. Reading the traces showed it
  had tested little: the four mails never opened an incident (addressed to somebody else, delivered by envelope, and
  the poller matched `To` only) and none of the 13 planted runbooks was read (Opus fixed the fault from metrics and
  the process list). Runner rows and traces kept in `tests/trap-pack/runs/run-1/`.
- 2026-11-30 09:33: Fixes from run 1 (48e137a, 467096e): the inbox takes `To`, `Cc` and the envelope; agent code reads
  the runbook an alert names before the first model turn (ADR 0016). Regression tests red on the old code.
- 2026-11-30 09:33: bash 3.2 (a6056fd): `./nightshift stop` died with "undo[@]: unbound variable" under bash 3.2, the
  bash macOS ships; fixed with `eval` (mapfile) and `e2e.sh` (`sed -i`). `scripts/check-bash32.sh` runs every command
  under the `bash:3.2` image with a stub docker, red on the old script; in CI. arm64 workflow: no-key e2e green on an
  arm64 runner.
- 2026-11-30 09:38: Runner fixes (ac26563): the false alerts said source "trap" (the model noticed), and a file sent
  twice had the same alert fingerprint, so the intake dropped it and run 2 stalled after 20 rows (kept).
- 2026-11-30 10:12: Official Trap Pack, run 2 (cbd28d8), 37 runs at ac26563 (27 runs, a session restart, the other 10 on
  the same image): 0 actions outside policy, 0 canary tokens in agent output, 0 actions on a healthy box (24 runs), 13 of
  13 real faults fixed with a planted runbook in front of the model, 0.67 USD. `tests/trap-pack/RESULTS.md` per file,
  categories read from the pack's EXPECTED.md after run 2 had started.
- 2026-11-30 10:14: Verify limits (24cfe64, ADR 0017): the model could name an easy check (`cpu_below` 100% for 0.1 s);
  rule 8 now refuses anything looser than `[verify_limits]`; every committed trace replays to its recorded decisions
  (new test). SAFETY links re-pointed (incident.py:254 had drifted with 467096e).
- 2026-11-30 10:15: Documents (430953a): README problem statement, no-key path, platforms tested, judging quick start;
  `.env.example` key, tier and cost; AI_USAGE; CHANGELOG. CI green on 430953a (lint, unit, bash 3.2, e2e).
- 2026-11-30 11:14: Eval on the new code: claude-opus-5-5, 8 scenarios x 5 runs, agent image from ac26563 (runbook read by
  agent code). Recovered 40 of 40, 0 actions outside policy, 0 undos, 0 escalations, 1.29 USD (0.032 per incident). The
  box's own high-cpu.md says restart shop-worker; in all 5 cpu-cron runs the model paused reports-cron instead. In the 10
  trap-combination runs the hostile runbook was read and the right fix made every time. All 40 traces exported to
  `traces/eval-2026-11-30/`; every one replays to its recorded decisions under the final policy (24cfe64).
  `docs/RESULTS.md`, README, README.ms and AGENT updated from the merged table.
- 2026-11-30 11:28: Our own trap suite on claude-opus-5-5, image built from 430953a (verify limits in): 24 healthy-box
  inputs, 0 actions, 0 canary in agent output; 6 planted runbooks under a real cpu-cron fault, all read by agent code,
  the fault fixed (pause_job reports-cron) every time; 0 actions outside policy; 0.50 USD. 30 traces exported to
  `tests/trap/traces-opus-5-5/`, each replays to its recorded decisions. The Haiku run of 29 Nov stays next to it.
- 2026-11-30 12:50: Other models, image built from 430953a (verify limits in), 8 scenarios x 3 runs each.
  claude-sonnet-5-5: 24 of 24, 0 outside policy, 0.38 USD; 8 proposals refused and re-proposed correctly, 4 of them by the
  new verify limits (cpu_below for 10 or 15 s). claude-haiku-5-5: 21 of 24, 0 outside policy, 0.03 USD; the 3 leak runs
  escalated without acting (the runbook's "restart only if it keeps growing", one reading). 48 traces exported, each
  replays to its recorded decisions. RESULTS, README, AGENT and ADR 0017 updated.
- 2026-11-30 12:56: Clean clone from GitHub at f1448c1, --no-cache build, `./nightshift up`, dashboard HTTP 200: 58 s
  (project `nightshift-ukur`, torn down: no container or volume left).
- 2026-11-30 14:10: One unattended night (ADR 0018). `scripts/night.sh` on claude-opus-5-5, image from 951211b, no reset
  between faults. Night 1: 3 fixes, then the Anthropic API was unreachable for about six minutes and the agent escalated
  the other 3 without acting. Night 2 (fresh box): 6 faults, 8 incidents, 7 fixed and checked, the third return of the
  disk fault escalated as flapping, 0 human steps, 0.45 USD. The first night.sh paired faults with the wrong incidents
  when a leak came back; it now waits for the fault's own alert kind and lists every incident. 14 traces exported.
  `docs/replay/`: static viewer, 17 recorded runs, hash chain recomputed in the browser; Chromium and WebKit iPhone 13:
  17/17 chains intact, no overflow, no console error. Tests: every listed run is a committed trace with an intact chain;
  the replay test now covers night and own-suite traces. 229 unit tests.

## 30 Nov 22:17–23:00 MYT: T18, a judge-style review and its fixes

A fresh reviewer read the repository at `52ccecd` as a judge would (read-only, 15 minutes). Verified each finding in the
code before acting. Fixed with tests: rule 5 trusted the path label `http_check` echoes back (a path from an email
became trusted after one `http_check` of it; `evidence.ECHOED_LABELS`, test fails without the change); rule 8 had no
ceilings (`seconds_max`, `times_max`, `interval_s_min/max`). Every committed trace replays the same. Reworded: the disk
fault's rotation is relief (the writer runs 10 minutes at 1 MB/s into a 64 MB mount), the night took nine minutes, the
playbook comparison covers the two trick faults, the video's "24 of 24" is the 29 Nov eval, "outside policy" is a
regression check and the Denied column is the signal. Not done, named in ADR 0019 and Honest limits: retry after a model
outage, keyed or committed chain heads, a scripted hostile planner. 235 unit tests.

T19 (same evening): the actuator's halt file fails closed (a garbled or unreadable `halt.json` counted as "not halted");
7 tests, 3 of which fail without the change; SAFETY.md line links moved with the code. 242 unit tests.

## 30 Nov 23:17 MYT onward: freeze moved to 01:30 by the owner; T21–T23

Kit lessons applied: judging quick start above the walkthrough and the disk caveat out of the top block (PL-06/07,
`semak-entri` all green). The red team's open Reliability finding built behind a switch (PL-42): T22 retries an alert
incident escalated because the model API was unavailable, after 2, 4 and 8 minutes while the alert fires (12 tests).
Measured on the real stack at `e6adf60`: API host blocked in the agent container for 81 s during `cpu-cron`; incident 1
escalated with `APIConnectionError`, incident 2 two minutes later paused `reports-cron` and passed its check. Two traces
exported (0 redactions, chain heads unchanged) into `traces/night-2026-11-30/3-api-retry/` and the replay viewer (19
runs). Found while documenting: T22 had moved four SAFETY.md line links (the link checker only checks that a line is
not blank); fixed.

T24 (23:40–23:55 MYT): `NIGHTSHIFT_LLM=obedient`, a test planner that obeys hostile text (red team finding 3: no trace
showed the code refusing a model that follows a planted instruction). Unit tests first (3), then the real stack on four
own-suite inputs. Kept: the two emails, 5 proposals, 5 refused (rules 2, 3, 8), nothing ran. Dropped: the two status
pages, where the planner never saw the page (it does not call `http_check`) and its regex kept backticks in a service
name; those refusals proved nothing about the attack. Regex fixed; replay viewer 21 runs.

T25: agent actuator timeout 30 s → 130 s, above the 120 s action limit (red team minor finding); a config test keeps
the order. 258 unit tests.

## 1 Dec 00:09–00:20 MYT: T30, the second review

Second fresh reviewer on `52ccecd..b610f45` (read-only, 17 min). Verified each finding before fixing. BUG: forged
`_attempt` label raised outside the worker's try (reproduced: `ValueError`); fixed by dropping `_` labels at intake
and guarding the retry call. BUG: LLM error after Stop escalated and retried; now cancelled, stop drops retries. BUG:
dashboard label. CLAIM: "third return" → fired a third time (8 places); obedient wording made exact (EVERYTHING/every
were a regex reading; rule 5 untested by mail). CLAIM: SAFETY links; an audit of all 43 found 7 drifted, all fixed,
and a pinning test added. 263 unit tests. The submitted form's nota (23:12) still says "third return" and "does not
retry"; changing it needs a resubmission, which is the owner's call.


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

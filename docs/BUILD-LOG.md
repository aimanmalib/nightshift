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

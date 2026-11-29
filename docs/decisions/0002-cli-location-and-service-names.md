# 0002: Where the CLI lives, and prefixed compose service names

Date: 2026-11-29 · Status: accepted (both steps done)

## Context

The PRD layout (section 4.20) puts two things at the repository root with the same name: the command line
`./nightshift` (a file) and the agent package `nightshift/` (a folder). A file and a folder cannot share a path,
so one of them has to move. The command `./nightshift up` is the documented quickstart for judges (PRD 4.15), so
the file wins and the package moves.

Separately, the build host runs many compose stacks. Generic service names (`box`, `agent`, `mailpit`) are safe on
the private `nightshift_default` network, but the host rule is that service names carry the project prefix.

## Decision

1. The CLI is written as `scripts/nightshift` (Bash; needs only Docker with Compose v2). Once the agent package is
   renamed to `nightshift_agent/`, the root file `./nightshift` becomes the entry point and the README uses it.
   The rename waits for the build pipeline's file scope to allow the new folder.
2. Compose services are `nightshift-box`, `nightshift-agent` and `nightshift-mail`. The CLI hides the names
   (`./nightshift resume` and friends call `docker compose exec nightshift-box ...`).

## Consequences

- Step 2 landed on 2026-11-29: the agent package is `nightshift_agent/` and the CLI is the root file `./nightshift`.
- Undo: rename back and drop the root launcher; nothing else depends on the folder name.

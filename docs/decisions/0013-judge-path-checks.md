# 0013. Judge path checks: clean-clone timing and README render

Date: 2026-11-29. Status: accepted.

## Context

The PRD asks for two timed clean-clone runs with `--no-cache` (H1) and for the repository page to be rendered in
Chromium and WebKit iPhone 13 with no broken image or anchor (G4). The repository is private until submission, so
github.com shows its page only to a signed-in user, and the build sandbox refuses calls to GitHub's markdown API.

## Decision

- `scripts/clean-clone-time.sh` clones the repository, copies `.env.example` to `.env`, runs
  `docker compose build --no-cache`, then `./nightshift up`, and stops the clock when the dashboard answers HTTP 200.
  Base images already on the machine are reused; the result page says so.
- `scripts/render-readme.py` renders both READMEs locally with markdown-it-py (HTML allowed, tables on) against the
  repository root, opens them in both browsers, and fails on a local image that does not load, a link to an untracked
  file, an in-page link with no heading under GitHub's slug rule, or horizontal overflow. External images are only
  reported.

## Consequences

The render is close to GitHub's but not identical (GitHub's stylesheet and sanitiser are not used). The CI badge and
the final page on github.com are checked again once the owner makes the repository public.

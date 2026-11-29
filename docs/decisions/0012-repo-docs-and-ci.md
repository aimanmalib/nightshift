# 0012: Repository documents, header images and CI

Date: 2026-11-29. Status: accepted.

## Context

PRD 4.16 lists the documents a judge opens (README with logo, GIF of a real run, results, safety summary, honest
limits, out of scope, AI disclosure; `AGENT.md`, `SAFETY.md` with file:line links, `AI_USAGE.md`, `.env.example`,
`.agentware.toml`, community files, CI). A few details were not decided there.

## Decisions

- **Header logo.** `brand/logo.svg` draws a light moon for dark backgrounds, so a transparent PNG disappears on
  GitHub's light theme. `brand/render-png.py` renders it onto a rounded tile in the dark background token
  (`#0b1010`) at 512 px; the README shows it at 112 px. The house tool's generic monogram was not used, because the
  dashboard already carries this mark.
- **README GIF.** Three dashboard captures from the real no-LLM runs of P5 (`docs/screens/`): a CPU alert, a stop
  during verification, a crashed service rolled back and checked. The caption says they come from the no-LLM mode.
  A capture of an Opus run belongs to the video slice, which records one anyway.
- **Code links in `SAFETY.md`** point at exact lines. `scripts/check-safety-links.py` fails when a linked line is
  missing, blank, or named differently in the link text; a unit test and CI run it, so a refactor that moves a
  guardrail cannot leave the safety page pointing at the wrong line.
- **CI** (`.github/workflows/ci.yml`): one job for ruff, unit tests and the link check; one job for `scripts/e2e.sh
  cpu crash stop` in the no-LLM mode. No API key is used in CI. No `dependabot.yml` during judging (PRD 4.16).
- **`OPENAI_API_KEY`** is listed in `.env.example` as reserved, with a note that the adapter is not built. The
  README out-of-scope line says the same instead of calling the adapter untested.
- **Contact address** in the code of conduct and security policy is the studio address already used in the README
  footer, not a personal one.

## Undo

Each item is a document or a script; reverting the commit removes it without touching the agent.

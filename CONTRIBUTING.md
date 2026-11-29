# Contributing

Thanks for looking. Night Shift is a hackathon project, so the bar for changes is simple: keep every action
reversible, keep the rules in code, and show it working.

## Set up

You need Docker with Compose v2, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run ruff check .
uv run pytest -q -m "not e2e and not pelayar"   # unit tests, no Docker needed
scripts/e2e.sh cpu crash stop                    # end-to-end in the no-LLM mode, needs Docker
```

`git config core.hooksPath .githooks` turns on the pre-commit secret scan (gitleaks).

## Rules for changes

- No delete operation, anywhere. A new action needs an undo in the actuator and a check in `config/policy.toml [verify]`.
- Safety rules live in code (`nightshift_agent/policy.py` and `box/actuator/guard.py`), never only in a prompt.
- Values that someone may want to change (limits, thresholds, prices, models, schedules) go in `config/*.toml`.
  Dashboard text goes in `web/i18n/en.json` and `web/i18n/ms.json`, both languages together.
- Python files stay under 400 lines.
- A bug fix comes with a test that fails on the old code.
- A design decision that changes behaviour gets a short record in `docs/decisions/`.
- If you change a line that `SAFETY.md` links to, update the link; `scripts/check-safety-links.py` fails otherwise.
- Never commit `.env`, API keys or raw traces. Export traces with `./nightshift export` before committing them.

## Pull requests

Describe what changed and how you tested it. CI runs lint, unit tests and the no-LLM end-to-end run.

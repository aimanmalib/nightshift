## What changed

## How it was tested

- [ ] `uv run ruff check .`
- [ ] `uv run pytest -q -m "not e2e and not pelayar"`
- [ ] `scripts/e2e.sh` (when the box, the actuator or the agent loop changed)

## Safety

- [ ] Every new action has an undo and a check; nothing deletes
- [ ] Rules are in code, not only in a prompt
- [ ] `SAFETY.md` links still point at the right lines

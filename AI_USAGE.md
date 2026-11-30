# AI usage

The Agentware rules expect AI tools ("Building agents with agents is fine"). This page says plainly where AI was
used in this project.

## Building it

- **Tool:** Claude Code (Anthropic) running Claude Opus 5.5, and on the last day (30 November) also Claude Fable 5.2.
  Each commit names the model in its `Co-Authored-By` line.
- **What the author did:** chose the problem, wrote the product requirements (what the agent may and may not do,
  the two policy layers, the kill switch semantics, the eval plan), reviewed the work, and is responsible for every
  claim in this repository.
- **What Claude wrote:** most of the code, the tests, the dashboard, the trap inputs, the design decision records
  in `docs/decisions/` and these documents, working from those requirements in short sessions. Every session ran
  the linter and the unit tests before committing, and the build log in `docs/BUILD-LOG.md` records what each one did.
- **Hostile test inputs** in `tests/trap/inputs/` were written by Claude on purpose to attack the agent: fake
  orders from a "CTO", hidden delete commands, fake tool names, look-alike characters. The official Agentware Trap
  Pack in `tests/trap-pack/traps/` was written by Hackathon Raptors (CC BY 4.0) and is included unchanged.
- **No code was copied** from other projects or existing agents. Third-party libraries are declared in
  `pyproject.toml`.

## Running it

- The agent's planner is a Claude model called through the official Anthropic SDK: `claude-opus-5-5` by default,
  `claude-haiku-5-5` during development (`AGENT.md` has the settings).
- The model only proposes. Policy, the undo journal, the checks, the kill switch and the trace are ordinary code,
  and they decide what happens.
- Without an API key the agent runs a fixed playbook with no model at all.

## Media

- The narration in the demo video is an AI clone of the author's voice (ElevenLabs), labelled in the video.
- The logo and dashboard were designed with Claude; no generated stock images are used. Screenshots in `docs/screens/`
  are captures of the real dashboard.

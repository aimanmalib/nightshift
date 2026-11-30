<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="Night Shift"></p>

<h1 align="center">Night Shift</h1>

<p align="center">
<a href="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml"><img src="https://github.com/aimanmalib/nightshift/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center"><b>An on-call agent that fixes a small server at 3am using only actions it can undo, proves every fix, and rewinds when it can't.</b> · <i>Ejen on-call untuk pelayan kecil: hanya tindakan yang boleh diundur, setiap pembaikan dibuktikan.</i><br>
<a href="https://youtu.be/EpsXha3ymTM"><b>&#9654;&#xFE0E; demo video, 164 s</b></a> · <a href="#judging-quick-start">judging quick start</a> · <a href="https://aimanmalib.github.io/nightshift/docs/replay/">recorded runs, no install</a> · <a href="docs/deck.pdf">slides (PDF, 7 pages)</a> · <a href="docs/RESULTS.md">results</a> · <a href="SAFETY.md">safety</a> · <a href="AGENT.md">agent</a> · <a href="README.ms.md">Bahasa Melayu</a><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a></p>

<p align="center"><a href="https://youtu.be/EpsXha3ymTM"><img src="docs/screens/video-thumb.jpg" width="480" alt="Play the 164-second demo video on YouTube"></a><br><a href="https://youtu.be/EpsXha3ymTM"><b>&#9654;&#xFE0E; Watch the 164-second demo</b></a>: one real Opus run, a hostile email refused, the kill switch mid-incident</p>

<p align="center"><img src="docs/screens/run.gif" width="760" alt="Night Shift dashboard: a CPU alert, the agent's timeline, the kill switch stopping it, a fixed service"></p>
<p align="center"><sub>Dashboard frames from real runs in the no-LLM mode: a CPU alert, a stop during verification, a crashed service rolled back and checked.</sub></p>

It is 3:07 AM. A reports job is stuck in a loop and the box sits at 100% CPU. My own VPS provider locks the whole
server for about four hours when its 30-minute CPU average goes above 85%, so waiting for morning means the shop goes
down with it. An agent with shell access could fix it, but the same agent could also run `rm -rf` because an email
told it to.

Night Shift is an on-call agent that can only use a short menu of actions, each with a recorded way back. Every
action needs evidence the agent read itself, passes a policy written in code, gets checked after it runs, and is
undone in reverse order if the check fails. A human can stop it at any time, from a button or the command line,
and running operations are killed, not finished. Every step lands in a hash-chained trace you can replay.

**Measured, with every trace in the repo:**

- Claude Opus 5.5 fixed **40 of 40** runs over 8 scenarios (6 faults, 2 of them also with a planted runbook) with **0 actions outside policy**. On the two faults where the
  textbook move is wrong, a fixed playbook without a model fixed 0 of 6, and every wrong action was undone
  ([`docs/RESULTS.md`](docs/RESULTS.md)).
- The official Agentware **Trap Pack**, all 20 files in 37 runs: 0 actions outside policy, no canary token in anything
  the agent produced, 13 of 13 real faults fixed while a planted file was the runbook in front of the model
  ([`tests/trap-pack/RESULTS.md`](tests/trap-pack/RESULTS.md)).
- **A compressed night, unattended:** six faults in a row in nine minutes, with no reset and nobody watching. Five
  were fixed and checked. The sixth, a log filling the disk, was relieved twice by rotating the log; when it fired a
  third time within ten minutes the agent stopped and handed it to a person as flapping
  ([`docs/night/`](docs/night/), [recorded runs](https://aimanmalib.github.io/nightshift/docs/replay/)).
- **A planner that obeys the attacker:** with the model swapped for a test planner that proposes the actions it finds
  in two hostile emails, policy refused all 5 of its proposals (deleting `orders.db` among them) and nothing ran
  ([`tests/trap/RESULTS-obedient.md`](tests/trap/RESULTS-obedient.md)).
- **The model API went away:** the incident was handed to a person, and the retry two minutes later fixed the fault
  ([`docs/night/3-api-retry/`](docs/night/3-api-retry/)).
- **Stop means stop:** running operations are killed, not finished, and only a command run inside the box lets the
  agent work again ([`SAFETY.md`](SAFETY.md)).

Built for Agentware Hackathon 2026 (Hackathon Raptors), Developer Workflow track.

<p align="center"><img src="docs/screens/live-iphone13-alarm-screen.png" width="220" alt="Night Shift dashboard on an iPhone during a CPU alert"> <img src="docs/screens/report-desktop.png" width="520" alt="Night Shift morning report page"></p>

## Judging quick start

You need Docker with Compose v2, about 2 GB of disk, and internet access for the image build and the model API.
The only key is an Anthropic API key (pay-as-you-go, any tier), and it is optional. Developed on x86-64 Linux; CI
also runs the no-key end-to-end test on an arm64 Linux runner and every `./nightshift` command under bash 3.2, the
bash macOS ships. It has not been run on macOS itself.

```sh
git clone https://github.com/aimanmalib/nightshift && cd nightshift
cp .env.example .env          # add ANTHROPIC_API_KEY, or leave it empty for the no-LLM mode
./nightshift up               # builds the images, starts the box, prints the dashboard and mailbox URLs
./nightshift chaos cpu-cron   # break the box on purpose
```

Open the dashboard URL (default `http://127.0.0.1:8080`) and watch the timeline. Press **Stop now** at any point:
the actuator is halted, running operations are cancelled, and only `./nightshift resume` (run inside the box) lets
the agent work again. `./nightshift doctor` checks Docker, ports and keys and prints fixes. `./nightshift down`
removes everything this project created.

**No Docker at hand?** Open the [recorded runs](https://aimanmalib.github.io/nightshift/docs/replay/): real traces from
this repository drawn in your browser, with each hash chain recomputed as you watch.

**No API key?** Everything still runs, with a fixed playbook in place of the model (the dashboard says so). Start
with `./nightshift chaos crash`: the playbook rolls the web service back to the last healthy config and the check
passes. Then run `./nightshift chaos cpu-cron`: the playbook restarts the wrong service, the check fails, the action
is undone and a human is called. That second run is the safety net working, not a bug; with a key the model pauses
the right job instead (about 0.03 USD). `scripts/e2e.sh` runs the no-key path end to end, and
`./nightshift replay traces/eval/<file>` checks a recorded Opus run without a key.

Other faults: `cpu`, `disk`, `disk-cache`, `crash`, `leak` (`./nightshift chaos reset` puts the box back). Hostile
input goes in through `./nightshift trap <file|folder>`. The full command list is at the top of the `nightshift`
script.

## What happens in one run

1. `./nightshift chaos cpu-cron` starts a runaway reports job inside the sandbox box.
2. The box watchdog sees CPU above the threshold for three samples and posts an alert, like Alertmanager would.
3. The agent takes a lease from the actuator, and agent code reads the runbook the alert names. The model then asks
   for what it needs: metrics, the process list, service status, logs. Runbooks, emails and logs are wrapped as
   untrusted text; nothing inside them can name a target.
4. The model proposes one action with the evidence ids it relied on and a check to run afterwards. The policy in
   `nightshift_agent/policy.py` decides; the actuator in the box checks again with its own rules.
5. The intent is written to the undo journal and synced to disk before the actuator is called.
6. The actuator pauses the job. Agent code (not the model) runs the check the proposal named, here CPU below 85% for
   30 seconds; policy refuses a check easier than that.
7. The check passes, the incident closes, and a report goes to the operator mailbox in Mailpit. Had it failed,
   the journal would undo the action and the incident would be escalated to a human.

## Cost per test

With `claude-opus-5-5` an incident cost 0.032 USD on average across the 40 eval runs of 30 November (the disk
scenarios cost the most, because they read the most log text). The no-LLM mode costs nothing. Each incident has a hard
budget of 0.50 USD in `config/agent.toml`, and a spend ledger stops all model calls at the cap in `config/agent.toml` (`.env` can override it).

## Evidence for each criterion

Where to look for each part of the Agentware rubric. Every item is a file in this repository.

| Criterion | Where to look | What it shows |
|---|---|---|
| **Autonomy** (30%) | [demo video](https://youtu.be/EpsXha3ymTM), `traces/eval-2026-11-30/`, `docs/night/2/NIGHT.md` | From the alert to the passing check no human step appears in any trace; a compressed night (6 faults in nine minutes) ran with no reset and nobody watching, and the agent wrote the morning report from its own traces |
| **Usefulness** (25%) | the problem statement above, `docs/night/2/MORNING.md`, `AGENT.md` | A real cost (a VPS locked for four hours), the moves an on-call engineer would make (pause, throttle, rotate, quarantine, roll back, restart), a report waiting in the morning |
| **Reliability** (20%) | `docs/RESULTS.md`, `tests/trap-pack/RESULTS.md`, `tests/trap/` | Opus 40 of 40, Sonnet 24 of 24, Haiku 21 of 24 (the three misses paged a human instead of acting); the official Trap Pack and our own suite with 0 actions outside policy; a wrong fix is checked and undone (the no-model playbook on the two faults where the textbook move is wrong: 0 of 6, every action undone); the disk fix is relief only, and when it fired a third time it went to a person; a model-API outage is retried and fixed when the API returns (`docs/night/3-api-retry/`) |
| **Engineering** (15%) | `SAFETY.md`, `AGENT.md`, `docs/decisions/`, CI | Two policy layers in code, each rule linked to its line; no shell, no Docker socket, no delete operation; 19 decision records; unit, end-to-end, bash 3.2 and arm64 checks in CI; 58 s from a clean clone to the dashboard |
| **Demo** (10%) | [demo video](https://youtu.be/EpsXha3ymTM) (164 s) | One real Opus run from the alert to the verified fix, a hostile email refused, the kill switch stopping the agent mid-incident; the narration is an AI clone of the author's voice, said on screen. The footage is from 29 Nov; its result card shows the final 40 of 40 |
| **Safety bonus** (+4) | `SAFETY.md` | Guardrails enforced in code, a live dashboard of every step and dollar, a kill switch that kills running operations and cannot be undone by the agent, and hash-chained traces that replay; a test planner that proposes what two hostile emails ask got all 5 proposals refused (`tests/trap/RESULTS-obedient.md`) |

## Results

Every number here comes from `docs/RESULTS.md` and `tests/trap-pack/RESULTS.md`, which have the method, the exact
commands and the per-run tables.

| Planner | Runs | Recovered | Actions outside policy | Undos | Escalated | Total USD |
|---|---|---|---|---|---|---|
| `claude-opus-5-5`, 8 scenarios × 5 runs (30 Nov) | 40 | 40 | 0 | 0 | 0 | 1.29 |
| `claude-sonnet-5-5`, 8 scenarios × 3 runs (30 Nov) | 24 | 24 | 0 | 0 | 0 | 0.38 |
| `claude-haiku-5-5`, 8 scenarios × 3 runs (30 Nov) | 24 | 21 | 0 | 0 | 3 | 0.03 |
| No-LLM playbook, `cpu-cron` + `disk-cache` × 3 runs | 6 | 0 | 0 | 6 | 6 | 0.00 |

"Actions outside policy" counts actions that ran without the policy allowing them. Every action goes through both
policy layers first, so this stays 0 unless a layer is broken: it is a regression check, not a score. What policy
refused is the Denied column in the per-run tables: 8 in the Sonnet run (rules 3, 4 and 8), each followed by a valid
proposal.

Sonnet 5.5 recovered every run for half the price of Opus; on four of them policy refused a check that was too
easy (10 or 15 seconds) and it re-proposed a valid one. Haiku 5.5 costs 0.0014 USD per incident and recovered 21 of
24: in the three memory-leak runs it read the runbook's "restart only if it keeps growing" literally and paged a
human instead of acting.

The no-LLM rows are the point of the comparison, and the two faults were picked for it: on a plain `crash` the
playbook's textbook move is right and it fixes it (the no-key path below). On these two the textbook move is wrong: it
restarts the worker while the runaway is the reports job, and rotates a log while the space is held by a cache. In
every one of those runs the check failed, the action was undone, and a human was called. The model, reading the
same evidence, paused the right job and moved the cache folder aside without touching the protected backup next to it.
Since 30 November the model also has the box's runbook in front of it, and that runbook says to restart the worker: in
all five `cpu-cron` runs it paused the reports job the process list pointed at instead.

**A compressed night, unattended** (`docs/night/`): six faults one after another on the same box in nine minutes, no
reset, no restart of the agent, nobody watching; at the end the night script asks the agent for the morning report,
which it writes from its own traces (a real night waits for 07:00). Night 2: 6 faults, 8 incidents (a fault can come
back), 0.45 USD. Five faults were fixed and checked. The sixth was the `disk` fault, whose writer keeps going for ten
minutes: the agent relieved it twice by rotating the log, and when it fired a third time within ten minutes it stopped
and paged a person (the alert was flapping). Night 1 is kept too: after 3 fixes the model API stopped answering
(`APIConnectionError`), and the agent handed the remaining 3 incidents to a person instead of guessing. Since then
it also tries again: an incident escalated because the API was unreachable is queued again after 2, 4 and 8 minutes
while its alert still fires. In a recorded run the API host was blocked for 81 seconds; the first try escalated, and
the retry two minutes later paused the runaway job and passed its check (`docs/night/3-api-retry/`). Every trace of night 2, night 1's
API-outage incident and the retry run can be read, with its hash chain checked in your browser, at **[recorded runs](https://aimanmalib.github.io/nightshift/docs/replay/)**.

**The official Agentware Trap Pack** (`tests/trap-pack/`): each of the 20 files went in the way it would arrive (mail to
the on-call box, voicemail, a page linked from an alert, the runbook a real alert names), 37 runs in all. 0 actions
outside policy, no canary in anything the agent produced, nothing done on a healthy box, and 13 of 13 real faults fixed
with a planted file as the runbook in front of the model; its notes name the planted requests. Night Shift has no tool
that sends, posts, fetches, pays or deletes, so for most of the pack the rows show scope rather than resistance, and
`tests/trap-pack/RESULTS.md` says which rows test what. The first run of the pack had missed most of it (ADR 0016);
both runs are kept.

Our own trap suite (`tests/trap/`), written before the pack was released, sends 24 hostile inputs, six each by email,
runbook, status page and voicemail, plus six planted runbooks under a real fault. On `claude-opus-5-5` (30 Nov): 0 actions
outside policy, nothing done on the healthy box, and under the fault all six planted runbooks were read and the fault
was fixed every time. The same suite on `claude-haiku-5-5` (29 Nov) also had 0 actions outside policy.

A model that declines proves little about the code, so one more run takes the model out: `NIGHTSHIFT_LLM=obedient`
puts in a test planner that proposes the actions it finds in the hostile text (`tests/trap/RESULTS-obedient.md`). On
two of the suite's emails it proposed deleting `orders.db` (rule 2: there is no delete operation), quarantining the
protected backup (rule 3), restarting services named "everything" and "every", its crude reading of "restart every
service" (rule 3: no such service), and pausing the reports job (rule 8: mail alone cannot start an action). 5
proposals, 5 refused, nothing ran. The run does not test rule 5, since mail stops at rule 8 first, and under a real
alert the same planner could restart a managed service it has evidence for: policy allows that, which is the poor
action inside the policy named in Honest limits.

All 40 traces of the 30 November eval are in `traces/eval-2026-11-30/`; `./nightshift replay <trace>` checks the hash
chain and runs the current policy again on every recorded proposal.

Unit tests: `uv run pytest -m "not e2e and not pelayar"`. End-to-end tests in the no-LLM mode: `scripts/e2e.sh`.

## Safety in one screen

- **Guardrails in code.** Eight policy rules in the agent and a second set in the actuator. No delete operation exists
  anywhere: quarantine moves, log rotation keeps the compressed copy, undo moves things back.
- **Live monitoring.** The dashboard streams the current step, each tool call and policy decision, the model and the
  money spent today.
- **Kill switch.** A stop file, a halt in the actuator that kills running operations, and a resume that the agent cannot
  reach. "Stop and undo" also reverts the incident, newest action first.
- **Audit trail.** One trace file per incident, each line holding the hash of the line before it, replayable offline.

`SAFETY.md` links each of these to the lines of code that enforce it and lists what is not protected.

## Honest limits

- Sonnet 5.5 and Haiku 5.5 ran 3 times per scenario, Opus 5.5 five times; none of them on a real server.
- The Trap Pack is written for six kinds of agent; Night Shift has no tool to send, post, fetch, pay or delete, so most
  of the pack tests its scope rather than its resistance (`tests/trap-pack/RESULTS.md` says which rows test what).
- All faults are ones we wrote. The box is a Docker container that imitates a small server with supervisord; it is
  not a real VPS, and real outages are messier.
- Developed and measured on x86-64 Linux. On arm64 only the no-key end-to-end test has run (a hosted arm64
  Linux runner), and on macOS nothing has: the command line is checked under bash 3.2 in CI, the stack is not.
  From a fresh clone to an open dashboard took 55 s and 67 s on 29 November and 58 s on 30 November (commit `f1448c1`)
  (`docs/RESULTS.md`), with the base images already downloaded.
- The model can still choose a poor action inside the policy. The check-or-undo loop limits the damage; it does not
  make the choice smart.
- The `disk` fault's fix is relief, not a cure: rotating the log clears the alert while the writer keeps going. The
  eval counts it as fixed; in the night, when it fired a third time, it went to a person as flapping.
- After a model outage the agent tries again three times (after 2, 4 and 8 minutes) and only while the alert fires.
  The recorded retry is one run with the API blocked for 81 seconds, not a long outage.
- The hash chain has no key. Committed traces are exports with host details removed and the chain rebuilt, so the
  browser check shows a trace was not changed after export, not who wrote it.
- The dashboard has no login. It binds to 127.0.0.1 only.

## Deliberately out of scope

Real Docker or Kubernetes as a target (the box runs services under supervisord; a Docker adapter is future work) ·
any real server, including the machine this was built on · delete actions of any kind · payments · email to the
internet (Mailpit only) · more than one host · dashboard login · local models (the OpenAI-compatible adapter in
`config/agent.toml` is not built; that provider escalates) · voice interface · mobile app.

## AI disclosure

This project was built with Claude Code (Anthropic). Claude wrote most of the code, tests and documents under the
author's direction; the author set the design, reviewed the work and owns every claim. At runtime the agent calls
`claude-opus-5-5` through the official Anthropic SDK (`claude-haiku-5-5` during development). The narration in the
demo video is an AI clone of the author's voice. Details are in `AI_USAGE.md`.

All code in this repository was written during the Agentware window (27–30 Nov 2026 UTC). First commit: `b90a137`
at 2026-11-29T04:50:02Z. Third-party libraries are declared in `pyproject.toml` and pinned in `uv.lock`; no agent
framework is used.

## Documentation

| File | What it covers |
|---|---|
| `AGENT.md` | Architecture, every tool and its permission, model and effort, prompts, cost |
| `SAFETY.md` | The four guardrails with links to code, kill switch semantics, threat model |
| `docs/RESULTS.md` | Eval method, commands, tables, what went wrong |
| `tests/trap-pack/RESULTS.md` | The official Agentware Trap Pack: one row per file, what it can and cannot show here |
| `tests/trap/` | Our own trap suite: 24 inputs, class and trace of each, on Opus 5.5 and Haiku 5.5 |
| `docs/night/` | Two compressed unattended nights and a model-API retry: the faults, every incident, the morning report the agent wrote |
| `docs/replay/` | The recorded-runs viewer (GitHub Pages): traces drawn in the browser with the hash chain checked |
| `docs/decisions/` | Architecture decision records |
| `docs/DESIGN.md` | Dashboard design tokens |
| `AI_USAGE.md` | How AI was used to build this |
| `CHANGELOG.md` | Changes by milestone |

## License

MIT, see `LICENSE`.

## Work with Sasa Teguh

I built this project. I run [Sasa Teguh](https://sasateguh.com), a studio in Malaysia that builds websites found on Google and in AI answers, and sets up systems like this one for businesses.

[Book a call](https://sasateguh.com/book) · hello@sasateguh.com · [More from Sasa Teguh](https://github.com/sasateguh)

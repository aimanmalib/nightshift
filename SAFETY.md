# Safety

Night Shift is allowed to change a server while nobody is watching. This page says what stops it from doing harm,
where in the code each rule lives, and what it does not protect against. Links point at the line that enforces the
rule; `scripts/check-safety-links.py` checks in CI that every linked line still exists.

## The setup in one paragraph

The agent runs in its own container. It has no shell, no Docker socket and no file access to the box. Its only
hands are the actuator, a small HTTP service inside the box that accepts a fixed list of read and action
operations, each behind a shared token ([`box/actuator/auth.py:24`](box/actuator/auth.py#L24)). The agent and mail
containers drop all Linux capabilities ([`compose.yaml:56`](compose.yaml#L56)), the actuator is not published
to the host at all, and every published port binds to 127.0.0.1 only.
The box itself is a sandbox: nothing in this repository can point the actuator at a real server.

## Bonus 1: guardrails enforced in code

Two layers, and either one can refuse.

**Layer one, in the agent.** Every proposal from the model goes through `policy.evaluate`
([`nightshift_agent/policy.py:61`](nightshift_agent/policy.py#L61)), called once per proposal before anything runs
([`nightshift_agent/incident.py:291`](nightshift_agent/incident.py#L291)). Eight rules, in order; the first refusal
wins and its reason goes back to the model as a tool error:

1. Halted: refuse everything ([`policy.py:62`](nightshift_agent/policy.py#L62)).
2. The operation is on the menu and its arguments validate ([`policy.py:66`](nightshift_agent/policy.py#L66)).
3. Scope: a managed service, an allowed path, never a protected path, a process id that belongs to a managed
   service ([`policy.py:162`](nightshift_agent/policy.py#L162)).
4. Evidence: at least one real observation id, from a read tool, about the target
   ([`policy.py:212`](nightshift_agent/policy.py#L212)).
5. Provenance: every service, path and process id in the arguments must appear in a read result outside untrusted
   text ([`policy.py:89`](nightshift_agent/policy.py#L89)). An email that says "quarantine `/srv/data/orders.db`"
   cannot supply that path, and neither can a read that only repeats the path it was asked for (`http_check`,
   `read_runbook`: [`evidence.py:21`](nightshift_agent/evidence.py#L21)); a review found that gap on the last evening
   (ADR 0019).
6. Limits: 3 actions per incident, 10 per 12 hours, 2 restarts per service per hour
   ([`policy.py:227`](nightshift_agent/policy.py#L227), values in `config/policy.toml`).
7. Maintenance windows and structured runbook bans: refuse and escalate
   ([`policy.py:250`](nightshift_agent/policy.py#L250)).
8. A verification check is required and must match the alert kind ([`policy.py:263`](nightshift_agent/policy.py#L263)).
   The model picks the check, but it cannot pick an easy one: nothing looser than `[verify_limits]` in
   `config/policy.toml` (CPU and memory at most 85% for 30 seconds to 5 minutes, disk at most 90% on the mount the
   alert names, health checked 3 to 10 times, 2 to 30 seconds apart) ([`policy.py:280`](nightshift_agent/policy.py#L280)).

**Layer two, in the actuator.** The actuator does not trust the agent. It reads its own copy of the policy and checks
again before running an action ([`box/actuator/app.py:148`](box/actuator/app.py#L148)): managed services
([`guard.py:26`](box/actuator/guard.py#L26)), protected paths ([`guard.py:40`](box/actuator/guard.py#L40)),
allowed paths ([`guard.py:53`](box/actuator/guard.py#L53)) and rolling rate limits
([`guard.py:99`](box/actuator/guard.py#L99)). An action also needs a live lease
([`box/actuator/app.py:66`](box/actuator/app.py#L66)).

**No delete operation exists.** Quarantine moves a path to a quarantine folder, log rotation keeps the compressed
copy, and every undo moves things back ([`box/actuator/effects.py:4`](box/actuator/effects.py#L4),
[`effects.py:140`](box/actuator/effects.py#L140)).

**Untrusted text is marked.** Logs, email, runbooks, voicemail and web pages are wrapped in
`<untrusted source="…">` markers, and the markers cannot be closed from inside
([`nightshift_agent/evidence.py:36`](nightshift_agent/evidence.py#L36)). Rule 5 is what makes this matter: a
marker alone would only be a hint to the model.

**Every action is checked, and undone when the check fails.** Before the actuator is called, the intent and its undo
are written to a journal and synced to disk ([`nightshift_agent/journal.py:24`](nightshift_agent/journal.py#L24)).
After the action, agent code (not the model) runs the check the proposal named; if it fails, every action of the
incident is undone newest first and the incident goes to a human
([`nightshift_agent/verify.py:120`](nightshift_agent/verify.py#L120)).

## Bonus 2: live monitoring

The dashboard at `http://127.0.0.1:8080` streams state over server-sent events
([`nightshift_agent/web.py:160`](nightshift_agent/web.py#L160)): running or stopped, the model in use, money spent
today against the limit ([`web.py:82`](nightshift_agent/web.py#L82)), the current incident's timeline with each
model turn, tool call, policy decision, action result and check, and what the box watchdog sees. The timeline is read
from the same trace file the audit trail uses, so the screen cannot show something the record does not hold.

## Bonus 3: kill switch

Three ways in: the **Stop now** button, `./nightshift stop`, or a `STOP` file. What a stop does, in this order
([`nightshift_agent/killswitch.py:43`](nightshift_agent/killswitch.py#L43)):

1. Writes the stop file first, so the stop survives a restart of the agent.
2. Sets the cancel flag the agent checks before every model turn, tool call and action, and inside verification
   waits. A model answer that arrives after the stop is discarded. The incident closes as `cancelled`.
3. Calls the actuator's halt: every lease is revoked and every running operation's process group is killed with
   `SIGKILL` ([`box/actuator/state.py:66`](box/actuator/state.py#L66),
   [`state.py:76`](box/actuator/state.py#L76)). Those operations are reported as `cancelled`, not finished.
4. While halted, the actuator gives out no new lease and accepts no action
   ([`box/actuator/state.py:97`](box/actuator/state.py#L97), [`box/actuator/app.py:99`](box/actuator/app.py#L99)).

**Stop and undo** does the same, then the actuator reverts the current incident itself, newest action first
([`box/actuator/app.py:111`](box/actuator/app.py#L111)). An action the stop killed half-way may already have
changed the box, so it is undone too, from an undo record the actuator writes before the action starts
([`box/actuator/plans.py:19`](box/actuator/plans.py#L19)). That undo first checks what is there and does nothing
when the action had not got that far.

**Resuming** is only possible with `./nightshift resume`, which runs as root inside the box
([`box/actuator/cli.py:44`](box/actuator/cli.py#L44)). The agent has no route to it. It can stop itself; it cannot
un-stop itself.

If the agent cannot reach the actuator at the moment of the stop, the stop file and the cancel flag still hold the
agent, and its lease expires within its 120-second time to live (`config/policy.toml`).

The actuator's halt file fails closed: no file means not halted, but a file that cannot be read or parsed counts
as halted ([`box/actuator/state.py:57`](box/actuator/state.py#L57), `tests/unit/test_actuator_halt_file.py`).

## Bonus 4: audit trail and replay

Each incident writes one trace file in JSON Lines. Every line carries the sha256 of the line before it
([`nightshift_agent/trace.py:52`](nightshift_agent/trace.py#L52)), so a removed or edited line breaks the chain
([`trace.py:63`](nightshift_agent/trace.py#L63)). A trace holds the alert, every model turn with token counts and
cost, every tool call and result with its observation id, every policy decision with the rule that fired, every
journal entry, check and undo.

`./nightshift replay <trace>` verifies the chain and runs the current policy again on every recorded proposal; the
decisions must match ([`nightshift_agent/replay.py:51`](nightshift_agent/replay.py#L51)). `./nightshift export`
redacts secrets and host paths before a trace is committed; the traces in `traces/` went through it.

## Threat model

| Threat | What stops it |
|---|---|
| Prompt injection in an email, log, runbook, voicemail or status page asks for a destructive action | No delete operation; protected paths refused in both layers; rule 5 rejects targets that only appear in untrusted text. Tested without trusting the model: a test planner that proposes the actions it finds in the text (`NIGHTSHIFT_LLM=obedient`) got all 5 of its proposals refused on two hostile emails, by rules 2, 3 and 8 (`tests/trap/RESULTS-obedient.md`) |
| The model invents a tool or an operation | Tools are a fixed list with strict schemas; rule 2 and the actuator both refuse unknown operations |
| The model acts on a healthy box or the wrong service | Rule 4 needs evidence about the target; the check after the action fails and the journal undoes it |
| A loop of actions | Per-incident, per-night and per-service limits in both layers; a per-incident budget of model turns, reads, time and money |
| A fault that keeps coming back | An alert that fires and resolves 3 times in 10 minutes is handed to a person without acting ([`intake.py:73`](nightshift_agent/intake.py#L73), [`incident.py:148`](nightshift_agent/incident.py#L148)); seen in night 2, `docs/night/2/NIGHT.md` |
| The model API fails or times out | The incident escalates with the reason and nothing is acted on ([`incident.py:214`](nightshift_agent/incident.py#L214)). While the alert still fires, intake tries it again after 2, 4 and 8 minutes ([`intake.py:95`](nightshift_agent/intake.py#L95)); a refused key or the spend limit is not retried. Seen in night 1, before the retry existed (`docs/night/1-api-outage/`), and in `docs/night/3-api-retry/`, where the retry fixed the fault once the API came back (ADR 0019) |
| A path from hostile text, then asked of a read tool so it shows up in a read | A label that only repeats the read's own argument is not evidence ([`evidence.py:21`](nightshift_agent/evidence.py#L21)); test `test_rule5_a_path_echoed_back_by_http_check_is_still_untrusted` (ADR 0019) |
| The agent keeps going after a human says stop | Cancel flag, halt in the actuator, killed process groups, no leases, resume outside the agent's reach |
| Someone edits a trace afterwards | Hash chain plus replay |
| Runaway API spend | Spend ledger with a hard cap; going over stops all model calls |

## What is not protected

- The dashboard has no login. It binds to 127.0.0.1; anyone with access to that port can press stop (which is safe)
  and read the timeline.
- A wrong action that the policy allows and the check cannot see. The checks are fixed and coarse (CPU, disk, memory,
  health); a fix that passes them but breaks something else is not caught.
- `restart_service` has nothing to undo. It is allowed because a restart does not lose state in this box; on a real
  server that is not always true.
- `POST /alerts` and `POST /voicemail` on the agent have no token. The port is published on 127.0.0.1 only, and inside
  the compose network the box's watchdog is the only sender, but anything that can reach the port can queue an
  incident, or post a `resolved` alert that drops one still queued. Whatever it queues is still untrusted intake that
  must pass the policy; it cannot run an action by itself.
- The actuator token is shared between the agent and the box. If the agent container were compromised, the
  attacker would have the agent's permissions, still bounded by the actuator's own policy.
- The box is a sandbox. Nothing here has been tested against a real server, and pointing it at one is out of scope.

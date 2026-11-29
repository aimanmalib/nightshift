# 0001: No agent framework; a hand-written loop

- Status: accepted
- Date: 2026-11-29

## Context

Night Shift acts on a running server. Every tool call has to pass two policy checks, write an undo record before it
runs, hold a valid lease, and be cancellable mid-flight when the operator presses stop. Frameworks such as LangGraph or
CrewAI are allowed by the event rules, but they own the loop: tool execution, retries and cancellation happen inside
their runtime.

## Decision

Write the agent loop by hand on top of the official `anthropic` Python SDK (manual tool-use loop, not the SDK tool
runner). The loop is small: read the alert, ask the model, check policy, journal, call the actuator, verify, repeat.

## Why

- Policy runs in our code between "model proposed" and "actuator called", on every step, with the reason returned to
  the model. No hook we have to trust a framework to call.
- Cancellation is ours: the stop button revokes the lease and kills the operation's process group. We know exactly which
  call was pending and record it as `cancelled`.
- The trace is ours: every step (saw, decided, called, got back) is written by the same code that did it.
- Fewer dependencies for a judge to install.

## Consequences

- We maintain retries, timeouts and budgets ourselves (configured in `config/agent.toml`).
- An OpenAI-compatible adapter (official `openai` SDK) is a thin second implementation of the same interface.

## Rollback

If the loop proves too costly to maintain, swap the planner for the SDK tool runner while keeping policy, journal and
lease checks in the tool functions themselves.

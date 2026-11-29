# Security policy

Night Shift is a sandbox demo: its actuator only ever acts on the box container started by `./nightshift up`.
Do not point it at a real server.

## Reporting a vulnerability

Please report security problems privately through GitHub: **Security → Report a vulnerability** on this repository.
If that is not available, email hello@sasateguh.com. Please do not open a public issue for a vulnerability.

Useful reports name the guardrail that failed (see `SAFETY.md`), the input that got through, and the trace file of
the incident if you have one.

## Supported versions

Only the latest commit on `main` is supported.

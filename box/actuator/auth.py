"""Bearer-token check for the actuator. Fail closed: no token configured = nothing is allowed."""

from __future__ import annotations

import hmac
import os

TOKEN_ENV = "ACTUATOR_TOKEN"  # noqa: S105 (name of the env var, not a secret)
MIN_TOKEN_LEN = 32


def configured_token() -> str | None:
    token = os.environ.get(TOKEN_ENV, "")
    return token if len(token) >= MIN_TOKEN_LEN else None


def token_ok(authorization: str | None, expected: str | None) -> bool:
    """True only for `Bearer <expected>` with a configured, long-enough token (constant-time compare)."""
    if not expected or not authorization:
        return False
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return False
    return hmac.compare_digest(value.encode(), expected.encode())

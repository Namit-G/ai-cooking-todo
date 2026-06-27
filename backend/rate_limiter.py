"""SlowAPI rate-limiting setup keyed by authenticated user ID."""

from __future__ import annotations

from starlette.requests import Request
from slowapi import Limiter

import config


def _get_user_key(request: Request) -> str:
    """Extract the authenticated user's ``sub`` claim from request state.

    Falls back to the client IP when auth hasn't populated the state yet
    (e.g. during pre-auth middleware processing or un-authed endpoints).
    """
    user: dict | None = getattr(request.state, "user", None)
    if user and user.get("sub"):
        return str(user["sub"])

    auth_header: str | None = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:]  # user-unique token string

    if request.client:
        return request.client.host
    return "anonymous"


limiter = Limiter(key_func=_get_user_key)


def _resolve_limit_value() -> str:
    """Evaluate the limit dynamically at request time to support configuration overrides."""
    return config.get_settings().rate_limit


def rate_limit(limit_value: str | None = None):
    """Return a SlowAPI limit decorator using either the supplied value or the

    configured default from ``Settings.rate_limit`` evaluated dynamically.
    """
    if limit_value is None:
        # Pass the callable itself to evaluate it dynamically per request
        return limiter.limit(_resolve_limit_value)
    return limiter.limit(limit_value)

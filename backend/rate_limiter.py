"""SlowAPI rate-limiting setup keyed by authenticated user ID."""

from __future__ import annotations

from starlette.requests import Request
from slowapi import Limiter

from config import get_settings


def _get_user_key(request: Request) -> str:
    """Extract the authenticated user's ``sub`` claim from request state.

    Falls back to the client IP when auth hasn't populated the state yet
    (e.g. during pre-auth middleware processing or un-authed endpoints).
    """
    # After verify_supabase_token runs the payload is typically stored in
    # request.state.user by the route itself.  However, SlowAPI calls the key
    # function *before* the route dependency executes, so we also inspect the
    # ``Authorization`` header as a best-effort key without fully decoding.
    user: dict | None = getattr(request.state, "user", None)
    if user and user.get("sub"):
        return str(user["sub"])

    # Fallback: use the raw bearer token (unique per user) to partition
    # limits, avoiding a full JWT decode in the hot path.
    auth_header: str | None = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:]  # the token string itself is user-unique

    # Last resort – rate-limit by client IP.
    if request.client:
        return request.client.host
    return "anonymous"


limiter = Limiter(key_func=_get_user_key)


def rate_limit(limit_value: str | None = None):
    """Return a SlowAPI limit decorator using either the supplied value or the
    configured default from ``Settings.rate_limit``.

    Usage::

        @router.get("/things")
        @rate_limit()          # uses settings default
        async def list_things(request: Request):
            ...
    """
    if limit_value is None:
        limit_value = get_settings().rate_limit
    return limiter.limit(limit_value)

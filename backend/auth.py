"""JWT authentication helpers for REST and WebSocket endpoints."""

from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import get_settings

_bearer_scheme = HTTPBearer()


def _decode_token(token: str) -> dict:
    """Shared decoder used by both HTTP and WS auth paths.

    Raises an HTTPException (401) on any failure so callers can simply
    propagate the result.
    """
    settings = get_settings()
    try:
        payload: dict = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        )

    if not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing 'sub' claim",
        )

    return payload


async def verify_supabase_token(
    cred: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> dict:
    """FastAPI dependency that validates the Bearer JWT and returns the decoded
    payload.  Attach to any route with ``Depends(verify_supabase_token)``.
    """
    return _decode_token(cred.credentials)


def verify_ws_token(token: str) -> dict:
    """Validate a JWT passed as a query parameter on a WebSocket connection.

    Raises the same HTTPException as the HTTP variant so the WS handler can
    catch and close the socket with an appropriate code.
    """
    return _decode_token(token)

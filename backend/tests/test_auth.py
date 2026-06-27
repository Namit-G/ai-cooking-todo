"""Unit tests for the JWT authentication layer."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
import pytest
from httpx import Response


@pytest.mark.asyncio
async def test_missing_auth_header_returns_401(app_client: AsyncClient):
    """If no Authorization header is provided, the bearer scheme returns 401."""
    response = await app_client.get("/api/profile")
    # Modern FastAPI HTTPBearer returns 401 Unauthorized for missing credentials
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio
async def test_invalid_jwt_returns_401(app_client: AsyncClient):
    """If a garbage token is provided, verify it is rejected with a 401."""
    headers = {"Authorization": "Bearer garbage-token-payload-values"}
    response = await app_client.get("/api/profile", headers=headers)
    assert response.status_code == 401
    assert "Invalid token" in response.json()["detail"]


@pytest.mark.asyncio
async def test_expired_jwt_returns_401(app_client: AsyncClient, create_test_token):
    """An expired JWT should trigger a 401 error."""
    expired_token = create_test_token(expired=True)
    headers = {"Authorization": f"Bearer {expired_token}"}
    response = await app_client.get("/api/profile", headers=headers)
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_valid_jwt_returns_success(app_client: AsyncClient, create_test_token):
    """A valid, signed JWT should successfully authenticate the request."""
    valid_token = create_test_token()
    headers = {"Authorization": f"Bearer {valid_token}"}

    # Mock the database fetch specifically inside the profiles router
    mock_db_response = Response(
        status_code=200,
        content=b'[{"id":"00000000-0000-0000-0000-000000000000","max_daily_budget_in_paise":30000,"allergies":[],"dietary_preferences":[],"default_servings":2,"default_address_id":"ADDR_CAL_9982"}]',
    )
    mock_db_response.request = AsyncMock()

    with patch("routers.profiles.httpx.AsyncClient") as mock_client_class:
        mock_client = mock_client_class.return_value.__aenter__.return_value
        mock_client.get = AsyncMock(return_value=mock_db_response)
        
        response = await app_client.get("/api/profile", headers=headers)
        assert response.status_code == 200
        assert response.json()["max_daily_budget_in_paise"] == 30000

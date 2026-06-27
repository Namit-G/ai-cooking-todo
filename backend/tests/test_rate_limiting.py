"""Unit tests for SlowAPI rate limiting."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient, Response

from config import Settings, get_settings


@pytest.mark.asyncio
async def test_rate_limiting_triggered(app_client: AsyncClient, create_test_token, monkeypatch):
    """Flood the endpoint and assert that a 429 Too Many Requests is returned."""
    # Clear the lru_cache first so the new monkeypatched Settings object is read
    get_settings.cache_clear()
    
    # 1. Override default rate limit setting to 2 per minute for testing
    test_settings = Settings(
        supabase_url="https://test-project.supabase.co",
        supabase_anon_key="test-anon-key",
        supabase_jwt_secret="test-jwt-signing-secret-key-must-be-long-enough",
        supabase_service_role_key="test-service-key",
        gemini_api_key="test-gemini-key",
        rate_limit="2/minute"
    )
    monkeypatch.setattr("config.get_settings", lambda: test_settings)

    # Mock DB response for profiles to prevent DB connection error
    mock_db_response = Response(
        status_code=200,
        content=b'[]',
    )
    mock_db_response.request = AsyncMock()

    token = create_test_token()
    headers = {"Authorization": f"Bearer {token}"}

    # Reset slowapi memory between test runs by patching the client inside profiles router
    with patch("routers.profiles.httpx.AsyncClient") as mock_client_class:
        mock_client = mock_client_class.return_value.__aenter__.return_value
        mock_client.get = AsyncMock(return_value=mock_db_response)

        # Request 1: OK
        res1 = await app_client.get("/api/profile", headers=headers)
        assert res1.status_code == 200

        # Request 2: OK
        res2 = await app_client.get("/api/profile", headers=headers)
        assert res2.status_code == 200

        # Request 3: Rate Limited (429)
        res3 = await app_client.get("/api/profile", headers=headers)
        assert res3.status_code == 429
        assert "exceeded" in res3.text.lower()

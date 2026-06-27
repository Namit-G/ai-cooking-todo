"""Shared pytest configuration and test fixtures."""

from __future__ import annotations

import time
from typing import AsyncGenerator
import jwt
import pytest
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport

from config import Settings, get_settings
from main import app as fastapi_app

TEST_JWT_SECRET = "test-jwt-signing-secret-key-must-be-long-enough"
TEST_USER_ID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture
def valid_jwt_payload() -> dict:
    """Return a dictionary representing a valid Supabase JWT payload."""
    now = int(time.time())
    return {
        "iss": "https://test.supabase.co/auth/v1",
        "sub": TEST_USER_ID,
        "aud": "authenticated",
        "exp": now + 3600,  # 1 hour in the future
        "iat": now,
        "role": "authenticated",
        "email": "tester@example.com",
    }


@pytest.fixture
def create_test_token(valid_jwt_payload: dict):
    """Factory fixture to create signed test tokens (valid or expired)."""
    def _create(payload_overrides: dict | None = None, expired: bool = False) -> str:
        payload = valid_jwt_payload.copy()
        if payload_overrides:
            payload.update(payload_overrides)
        if expired:
            payload["exp"] = int(time.time()) - 3600  # 1 hour ago
        return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")
    return _create


@pytest.fixture(autouse=True)
def mock_settings(monkeypatch):
    """Automatically configure settings mock with testing variables."""
    get_settings.cache_clear()
    test_settings = Settings(
        supabase_url="https://test-project.supabase.co",
        supabase_anon_key="test-anon-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
        supabase_service_role_key="test-service-key",
        gemini_api_key="test-gemini-key",
        rate_limit="100/minute"  # elevated rate limit for testing to prevent false negatives
    )
    monkeypatch.setattr("config.get_settings", lambda: test_settings)
    yield test_settings
    get_settings.cache_clear()


@pytest.fixture
async def app_client() -> AsyncGenerator[AsyncClient, None]:
    """Provide an HTTPX AsyncClient for route testing."""
    async with AsyncClient(
        transport=ASGITransport(app=fastapi_app),
        base_url="http://test",
    ) as ac:
        yield ac

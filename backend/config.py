"""Application configuration loaded from environment variables via Pydantic BaseSettings."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All environment-driven configuration for the backend.

    Values are loaded from a .env file if present, with real env vars taking
    precedence. Default placeholder values are provided to prevent import-time
    failures during testing or initial scaffolding.
    """

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8",
        extra="ignore"
    )

    supabase_url: str = "https://placeholder-url.supabase.co"
    supabase_anon_key: str = "placeholder-anon-key"
    supabase_jwt_secret: str = "placeholder-jwt-secret-must-be-long-enough-for-testing"
    supabase_service_role_key: str = "placeholder-service-role-key"
    gemini_api_key: str = "placeholder-gemini-api-key"
    rate_limit: str = "30/minute"


@lru_cache()
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is read only once."""
    return Settings()

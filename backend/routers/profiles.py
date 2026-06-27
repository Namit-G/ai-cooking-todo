"""User profiles router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
import httpx

from auth import verify_supabase_token
from config import get_settings
from rate_limiter import rate_limit
from schemas import UserProfile, UserProfileUpdate

router = APIRouter(prefix="/api/profile", tags=["profiles"])


@router.get("", response_model=UserProfile)
@rate_limit()
async def get_profile(
    request: Request,
    user: dict = Depends(verify_supabase_token),
):
    """Fetch the authenticated user's profile from Supabase."""
    settings = get_settings()
    user_id = user["sub"]

    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }

    url = f"{settings.supabase_url}/rest/v1/profiles?id=eq.{user_id}&select=*"

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            profiles = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database query failed: {str(exc)}",
            )

    if not profiles:
        # Fallback: if trigger hasn't run yet, return defaults
        return UserProfile()

    return UserProfile(**profiles[0])


@router.put("", response_model=UserProfile)
@rate_limit()
async def update_profile(
    request: Request,
    profile_update: UserProfileUpdate,
    user: dict = Depends(verify_supabase_token),
):
    """Upsert/update the authenticated user's profile in Supabase."""
    settings = get_settings()
    user_id = user["sub"]

    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

    # Fetch current profile to merge values
    current_profile = await get_profile(request, user)
    updated_data = current_profile.model_dump()

    # Apply updates
    update_dict = profile_update.model_dump(exclude_unset=True)
    updated_data.update(update_dict)
    updated_data["id"] = user_id

    url = f"{settings.supabase_url}/rest/v1/profiles"

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            # POST with resolution=merge-duplicates acts as upsert (ON CONFLICT (id) DO UPDATE)
            headers["Prefer"] = "resolution=merge-duplicates,return=representation"
            response = await client.post(url, json=updated_data, headers=headers)
            response.raise_for_status()
            updated_profiles = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update profile: {str(exc)}",
            )

    if not updated_profiles:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Profile update succeeded but no representation returned",
        )

    return UserProfile(**updated_profiles[0])

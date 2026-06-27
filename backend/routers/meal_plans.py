"""Meal plans router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
import httpx

from auth import verify_supabase_token
from config import get_settings
from rate_limiter import rate_limit
from schemas import (
    MealPlanRequest,
    MealPlanResponse,
    MealPlanListItem,
    UserProfile,
)
from gemini_text import generate_meal_plan
from budget_engine import check_and_substitute
from routers.profiles import get_profile

router = APIRouter(prefix="/api/meal-plans", tags=["meal-plans"])


@router.post("", response_model=MealPlanResponse)
@rate_limit()
async def create_meal_plan(
    request: Request,
    meal_plan_req: MealPlanRequest,
    user: dict = Depends(verify_supabase_token),
):
    """Generate a new daily meal plan based on context and user profile."""
    settings = get_settings()
    user_id = user["sub"]

    # 1. Fetch user profile
    profile = await get_profile(request, user)

    # 2. Generate initial meal plan via Gemini REST API
    initial_plan = await generate_meal_plan(meal_plan_req.context, profile)

    # 3. Optimize budget & allergy substitutions
    final_plan = await check_and_substitute(initial_plan, profile, settings.gemini_api_key)

    # 4. Save to Supabase
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

    db_row = {
        "user_id": user_id,
        "context": meal_plan_req.context,
        "plan_data": final_plan.model_dump(),
        "total_cost_paise": final_plan.total_cost_paise,
        "budget_limit_paise": final_plan.budget_limit_paise,
        "is_within_budget": final_plan.is_within_budget,
        "substitutions_count": len(final_plan.substitutions_applied),
    }

    url = f"{settings.supabase_url}/rest/v1/meal_plans"

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.post(url, json=db_row, headers=headers)
            response.raise_for_status()
            saved_rows = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to save meal plan to database: {str(exc)}",
            )

    if not saved_rows:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Meal plan saved but no row returned",
        )

    saved_row = saved_rows[0]
    return MealPlanResponse(
        id=str(saved_row["id"]),
        context=saved_row["context"],
        plan=final_plan,
        created_at=saved_row["created_at"],
    )


@router.get("", response_model=list[MealPlanListItem])
@rate_limit()
async def list_meal_plans(
    request: Request,
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(verify_supabase_token),
):
    """List the user's saved meal plans ordered by created_at DESC."""
    settings = get_settings()
    user_id = user["sub"]

    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }

    # Query with order and pagination limit/offset
    url = (
        f"{settings.supabase_url}/rest/v1/meal_plans"
        f"?user_id=eq.{user_id}"
        "&order=created_at.desc"
        f"&limit={limit}"
        f"&offset={offset}"
        "&select=id,context,total_cost_paise,is_within_budget,created_at"
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            items = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database query failed: {str(exc)}",
            )

    return [
        MealPlanListItem(
            id=str(item["id"]),
            context=item["context"],
            total_cost_paise=item["total_cost_paise"],
            is_within_budget=item["is_within_budget"],
            created_at=item["created_at"],
        )
        for item in items
    ]


@router.get("/{plan_id}", response_model=MealPlanResponse)
@rate_limit()
async def get_meal_plan(
    request: Request,
    plan_id: str,
    user: dict = Depends(verify_supabase_token),
):
    """Retrieve a specific meal plan by its ID."""
    settings = get_settings()
    user_id = user["sub"]

    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }

    url = (
        f"{settings.supabase_url}/rest/v1/meal_plans"
        f"?id=eq.{plan_id}"
        f"&user_id=eq.{user_id}"
        "&select=*"
    )

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            plans = response.json()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Database query failed: {str(exc)}",
            )

    if not plans:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Meal plan not found or access denied",
        )

    plan_row = plans[0]
    return MealPlanResponse(
        id=str(plan_row["id"]),
        context=plan_row["context"],
        plan=plan_row["plan_data"],
        created_at=plan_row["created_at"],
    )

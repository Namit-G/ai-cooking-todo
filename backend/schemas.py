"""Pydantic models shared across the application.

Every monetary value is stored as an **integer in paise** (1 INR = 100 paise).
Floats are never used for money.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Meal / ingredient building blocks
# ---------------------------------------------------------------------------

class IngredientItem(BaseModel):
    """A single ingredient with quantity, unit, and estimated price in paise."""

    name: str
    quantity: str
    unit: str
    estimated_price_paise: int = Field(ge=0)


class MealItem(BaseModel):
    """One meal (e.g. a breakfast dish) with preparation steps."""

    name: str
    prep_time_minutes: int = Field(ge=1)
    steps: list[str] = Field(min_length=1)
    ingredients: list[IngredientItem] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Budget / substitution records
# ---------------------------------------------------------------------------

class SubstitutionRecord(BaseModel):
    """Tracks a single ingredient replacement made by the budget engine."""

    original_name: str
    original_price_paise: int = Field(ge=0)
    replacement_name: str
    replacement_price_paise: int = Field(ge=0)
    reason: str  # 'budget' | 'allergy'
    savings_paise: int = Field(ge=0)


class GroceryListItem(BaseModel):
    """One line item on the consolidated grocery list."""

    name: str
    total_quantity: str
    unit: str
    price_paise: int = Field(ge=0)


# ---------------------------------------------------------------------------
# The main cooking to-do list
# ---------------------------------------------------------------------------

class CookingTodoList(BaseModel):
    """Complete daily cooking plan produced by Gemini and refined by the
    budget engine."""

    breakfast: list[MealItem]
    lunch: list[MealItem]
    dinner: list[MealItem]
    grocery_list: list[GroceryListItem]
    substitutions_applied: list[SubstitutionRecord] = []
    total_cost_paise: int = Field(ge=0)
    budget_limit_paise: int = Field(gt=0)
    is_within_budget: bool


# ---------------------------------------------------------------------------
# User profile
# ---------------------------------------------------------------------------

class UserProfile(BaseModel):
    """Persisted user preferences stored in Supabase."""

    max_daily_budget_in_paise: int = Field(default=50000, gt=0)
    allergies: list[str] = []
    dietary_preferences: list[str] = []
    default_servings: int = Field(default=2, ge=1, le=10)
    default_address_id: str = "ADDR_CAL_9982"


class UserProfileUpdate(BaseModel):
    """Partial update payload for the profile endpoint."""

    max_daily_budget_in_paise: int | None = Field(default=None, gt=0)
    allergies: list[str] | None = None
    dietary_preferences: list[str] | None = None
    default_servings: int | None = Field(default=None, ge=1, le=10)


# ---------------------------------------------------------------------------
# Meal-plan request / response
# ---------------------------------------------------------------------------

class MealPlanRequest(BaseModel):
    """User's free-text description of the day / occasion."""

    context: str = Field(min_length=10, max_length=2000)


class MealPlanResponse(BaseModel):
    """Full meal plan as returned to the client."""

    id: str
    context: str
    plan: CookingTodoList
    created_at: str


class MealPlanListItem(BaseModel):
    """Summary representation used in the list endpoint."""

    id: str
    context: str
    total_cost_paise: int
    is_within_budget: bool
    created_at: str

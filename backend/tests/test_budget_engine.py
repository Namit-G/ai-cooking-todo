"""Unit tests for the budget optimization and ingredient substitution engine."""

from __future__ import annotations

from unittest.mock import patch, AsyncMock
import pytest

from budget_engine import check_and_substitute
from schemas import CookingTodoList, MealItem, IngredientItem, GroceryListItem, UserProfile


@pytest.fixture
def sample_meal_plan() -> CookingTodoList:
    """Provide a standard, baseline meal plan for testing."""
    return CookingTodoList(
        breakfast=[
            MealItem(
                name="Saffron Almond Oatmeal",
                prep_time_minutes=10,
                steps=["Boil oats", "Add saffron and almonds"],
                ingredients=[
                    IngredientItem(name="Saffron", quantity="1", unit="g", estimated_price_paise=25000),
                    IngredientItem(name="Oats", quantity="100", unit="g", estimated_price_paise=2000),
                ]
            )
        ],
        lunch=[
            MealItem(
                name="Simple Rice and Dal",
                prep_time_minutes=20,
                steps=["Cook rice", "Cook dal"],
                ingredients=[
                    IngredientItem(name="Basmati Rice", quantity="200", unit="g", estimated_price_paise=3000),
                    IngredientItem(name="Masoor Dal", quantity="100", unit="g", estimated_price_paise=2000),
                ]
            )
        ],
        dinner=[
            MealItem(
                name="Paneer Bhurji",
                prep_time_minutes=15,
                steps=["Crumble paneer", "Saute veggies", "Mix"],
                ingredients=[
                    IngredientItem(name="Paneer", quantity="200", unit="g", estimated_price_paise=13000),
                ]
            )
        ],
        grocery_list=[
            GroceryListItem(name="Saffron", total_quantity="1", unit="g", price_paise=25000),
            GroceryListItem(name="Oats", total_quantity="100", unit="g", price_paise=2000),
            GroceryListItem(name="Basmati Rice", total_quantity="200", unit="g", price_paise=3000),
            GroceryListItem(name="Masoor Dal", total_quantity="100", unit="g", price_paise=2000),
            GroceryListItem(name="Paneer", total_quantity="200", unit="g", price_paise=13000),
        ],
        substitutions_applied=[],
        total_cost_paise=45000,
        budget_limit_paise=30000,
        is_within_budget=False
    )


@pytest.mark.asyncio
async def test_under_budget_no_substitution(sample_meal_plan):
    """If the plan is within budget, no optimizations/substitutions are needed."""
    profile = UserProfile(max_daily_budget_in_paise=50000, allergies=[])
    
    # Run budget check
    final_plan = await check_and_substitute(sample_meal_plan, profile, "mock-api-key")
    
    assert len(final_plan.substitutions_applied) == 0
    assert final_plan.is_within_budget is True
    assert final_plan.total_cost_paise == 45000


@pytest.mark.asyncio
async def test_over_budget_triggers_substitution(sample_meal_plan):
    """If the plan is over budget, substitute the most expensive items to fit budget."""
    profile = UserProfile(max_daily_budget_in_paise=30000, allergies=[])

    # Saffron is the most expensive (25000 paise).
    # We mock the substitution API to suggest cardamoms instead (cheaper at 3000 paise).
    mock_gemini_resp = {
        "name": "Cardamom",
        "estimated_price_paise": 3000
    }

    with patch("budget_engine._suggest_substitution", return_value=mock_gemini_resp):
        final_plan = await check_and_substitute(sample_meal_plan, profile, "mock-api-key")
        
        # Saffron (25000) replaced by Cardamom (3000) -> savings of 22000.
        # New total = 45000 - 22000 = 23000. This is <= 30000.
        assert len(final_plan.substitutions_applied) == 1
        assert final_plan.substitutions_applied[0].original_name == "Saffron"
        assert final_plan.substitutions_applied[0].replacement_name == "Cardamom"
        assert final_plan.substitutions_applied[0].reason == "budget"
        assert final_plan.total_cost_paise == 23000
        assert final_plan.is_within_budget is True

        # Check that individual meal ingredients got updated
        breakfast_ings = [ing.name for ing in final_plan.breakfast[0].ingredients]
        assert "Cardamom" in breakfast_ings
        assert "Saffron" not in breakfast_ings


@pytest.mark.asyncio
async def test_allergy_substitution(sample_meal_plan):
    """If an ingredient matches an allergy, it must be substituted regardless of budget."""
    # Paneer costs 13000. Total budget is 50000 (so within budget).
    # But user is allergic to dairy/paneer.
    profile = UserProfile(max_daily_budget_in_paise=50000, allergies=["Paneer"])

    mock_gemini_resp = {
        "name": "Tofu",
        "estimated_price_paise": 9000
    }

    with patch("budget_engine._suggest_substitution", return_value=mock_gemini_resp):
        final_plan = await check_and_substitute(sample_meal_plan, profile, "mock-api-key")
        
        assert len(final_plan.substitutions_applied) == 1
        assert final_plan.substitutions_applied[0].original_name == "Paneer"
        assert final_plan.substitutions_applied[0].replacement_name == "Tofu"
        assert final_plan.substitutions_applied[0].reason == "allergy"
        assert final_plan.is_within_budget is True


@pytest.mark.asyncio
async def test_max_iterations_safeguard(sample_meal_plan):
    """Ensure that if substitution fails to reach the budget limit, it aborts after 5 iterations."""
    profile = UserProfile(max_daily_budget_in_paise=10000, allergies=[])

    # Mock substitution to return an ingredient that is slightly cheaper but not enough to reach 10000.
    # We will trigger the maximum iteration safeguard.
    mock_gemini_resp = {
        "name": "Slightly Cheaper Item",
        "estimated_price_paise": 24000
    }

    with patch("budget_engine._suggest_substitution", return_value=mock_gemini_resp):
        final_plan = await check_and_substitute(sample_meal_plan, profile, "mock-api-key")
        
        # It should try substituting up to 5 times (max_iterations) and stop
        assert len(final_plan.substitutions_applied) <= 5
        assert final_plan.is_within_budget is False

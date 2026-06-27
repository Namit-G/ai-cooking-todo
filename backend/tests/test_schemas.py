"""Unit tests for the Pydantic schema validation models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from schemas import CookingTodoList, IngredientItem, MealItem, GroceryListItem


def test_valid_cooking_todo_list_parses():
    """Ensure a structurally correct dictionary parses successfully."""
    valid_data = {
        "breakfast": [
            {
                "name": "Oatmeal",
                "prep_time_minutes": 10,
                "steps": ["Boil water", "Add oats"],
                "ingredients": [
                    {"name": "Oats", "quantity": "50", "unit": "g", "estimated_price_paise": 1000}
                ]
            }
        ],
        "lunch": [],
        "dinner": [],
        "grocery_list": [
            {"name": "Oats", "total_quantity": "50", "unit": "g", "price_paise": 1000}
        ],
        "substitutions_applied": [],
        "total_cost_paise": 1000,
        "budget_limit_paise": 30000,
        "is_within_budget": True
    }
    
    plan = CookingTodoList(**valid_data)
    assert plan.total_cost_paise == 1000
    assert len(plan.breakfast) == 1
    assert plan.is_within_budget is True


def test_missing_required_fields_raises_error():
    """Validation should fail if mandatory fields are omitted."""
    invalid_data = {
        "breakfast": [],
        "lunch": [],
        # dinner is missing
        "grocery_list": [],
        "total_cost_paise": 0,
        "budget_limit_paise": 30000,
        "is_within_budget": True
    }

    with pytest.raises(ValidationError):
        CookingTodoList(**invalid_data)


def test_float_paise_fields_are_rejected():
    """Floating point numbers for paise fields should raise a validation error."""
    invalid_data = {
        "breakfast": [],
        "lunch": [],
        "dinner": [],
        "grocery_list": [
            {"name": "Oats", "total_quantity": "50", "unit": "g", "price_paise": 10.50}  # float
        ],
        "substitutions_applied": [],
        "total_cost_paise": 1050,
        "budget_limit_paise": 30000,
        "is_within_budget": True
    }

    with pytest.raises(ValidationError):
        CookingTodoList(**invalid_data)

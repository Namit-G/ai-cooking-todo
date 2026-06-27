"""Gemini text generation service using the Google Generative Language REST API."""

from __future__ import annotations

import json
from typing import Any
import httpx
from fastapi import HTTPException, status

from config import get_settings
from schemas import CookingTodoList, UserProfile

# JSON schema for structured Gemini output matching the CookingTodoList Pydantic model
COOKING_TODO_LIST_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "breakfast": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING", "description": "Name of the breakfast dish"},
                    "prep_time_minutes": {"type": "INTEGER", "description": "Prep time in minutes"},
                    "steps": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Step by step instructions"},
                    "ingredients": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "name": {"type": "STRING", "description": "Ingredient name"},
                                "quantity": {"type": "STRING", "description": "Quantity amount e.g. '200', '1'"},
                                "unit": {"type": "STRING", "description": "Unit e.g. 'g', 'ml', 'piece'"},
                                "estimated_price_paise": {"type": "INTEGER", "description": "Estimated price in paise"}
                            },
                            "required": ["name", "quantity", "unit", "estimated_price_paise"]
                        }
                    }
                },
                "required": ["name", "prep_time_minutes", "steps", "ingredients"]
            }
        },
        "lunch": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "prep_time_minutes": {"type": "INTEGER"},
                    "steps": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "ingredients": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "name": {"type": "STRING"},
                                "quantity": {"type": "STRING"},
                                "unit": {"type": "STRING"},
                                "estimated_price_paise": {"type": "INTEGER"}
                            },
                            "required": ["name", "quantity", "unit", "estimated_price_paise"]
                        }
                    }
                },
                "required": ["name", "prep_time_minutes", "steps", "ingredients"]
            }
        },
        "dinner": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "prep_time_minutes": {"type": "INTEGER"},
                    "steps": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "ingredients": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "name": {"type": "STRING"},
                                "quantity": {"type": "STRING"},
                                "unit": {"type": "STRING"},
                                "estimated_price_paise": {"type": "INTEGER"}
                            },
                            "required": ["name", "quantity", "unit", "estimated_price_paise"]
                        }
                    }
                },
                "required": ["name", "prep_time_minutes", "steps", "ingredients"]
            }
        },
        "grocery_list": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING", "description": "Consolidated ingredient name"},
                    "total_quantity": {"type": "STRING", "description": "Deduplicated/summed quantity string"},
                    "unit": {"type": "STRING", "description": "Unit e.g. 'g', 'ml', 'piece'"},
                    "price_paise": {"type": "INTEGER", "description": "Total estimated cost in paise for this item"}
                },
                "required": ["name", "total_quantity", "unit", "price_paise"]
            }
        },
        "substitutions_applied": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "original_name": {"type": "STRING"},
                    "original_price_paise": {"type": "INTEGER"},
                    "replacement_name": {"type": "STRING"},
                    "replacement_price_paise": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                    "savings_paise": {"type": "INTEGER"}
                },
                "required": ["original_name", "original_price_paise", "replacement_name", "replacement_price_paise", "reason", "savings_paise"]
            }
        },
        "total_cost_paise": {"type": "INTEGER", "description": "Sum of all prices in grocery_list in paise"},
        "budget_limit_paise": {"type": "INTEGER", "description": "User's max daily budget in paise"},
        "is_within_budget": {"type": "BOOLEAN", "description": "Whether total_cost_paise <= budget_limit_paise"}
    },
    "required": ["breakfast", "lunch", "dinner", "grocery_list", "substitutions_applied", "total_cost_paise", "budget_limit_paise", "is_within_budget"]
}


async def generate_meal_plan(context: str, profile: UserProfile) -> CookingTodoList:
    """Generate a structured daily meal plan using the Gemini API.

    Validates output against the CookingTodoList schema.
    """
    settings = get_settings()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"

    # Construct allergies list and dietary info for the prompt
    allergies_str = ", ".join(profile.allergies) if profile.allergies else "None"
    dietary_str = ", ".join(profile.dietary_preferences) if profile.dietary_preferences else "Standard/No restriction"

    system_instruction = (
        "You are an elite cooking assistant. Generate a structured daily meal plan (Breakfast, Lunch, Dinner) "
        "and a consolidated, deduplicated grocery list based on the user's daily context. "
        "Follow these rules strictly:\n"
        f"1. Scale all recipes to {profile.default_servings} servings.\n"
        f"2. Strictly avoid these allergens: {allergies_str}.\n"
        f"3. Strictly adhere to these dietary preferences: {dietary_str}.\n"
        "4. Estimate ingredient costs realistically based on the current Indian market (Kolkata region). "
        "Use integers representing prices in paise (e.g. ₹45.50 -> 4550, ₹100 -> 10000). Never use floats for pricing.\n"
        "5. The total budget limit is set by the user. Calculate the total cost of all grocery items and fill "
        "total_cost_paise and is_within_budget. If it is over budget, do NOT perform substitutions yet, just mark "
        "is_within_budget as false and total_cost_paise as it is. The budget engine will handle optimization.\n"
        "6. Output must strictly conform to the requested JSON schema."
    )

    request_body = {
        "contents": [
            {
                "parts": [
                    {"text": f"User context for today: {context}\n\nBudget limit in paise: {profile.max_daily_budget_in_paise}"}
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": COOKING_TODO_LIST_SCHEMA,
            "temperature": 0.2
        },
        "systemInstruction": {
            "parts": [
                {"text": system_instruction}
            ]
        }
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.post(url, json=request_body)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Gemini API request failed: {exc.response.text}"
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to connect to Gemini API: {str(exc)}"
            )

    try:
        response_data = response.json()
        candidates = response_data.get("candidates", [])
        if not candidates:
            raise ValueError("No candidates returned from Gemini")
        
        text = candidates[0]["content"]["parts"][0]["text"]
        plan_dict = json.loads(text)
        
        # Override budget_limit_paise to match the profile just in case model makes mistake
        plan_dict["budget_limit_paise"] = profile.max_daily_budget_in_paise
        plan_dict["is_within_budget"] = plan_dict["total_cost_paise"] <= profile.max_daily_budget_in_paise
        
        return CookingTodoList(**plan_dict)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini returned invalid or schema-nonconforming JSON: {str(exc)}"
        )

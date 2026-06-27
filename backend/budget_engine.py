"""Allergy checking and budget-optimized ingredient substitution engine."""

from __future__ import annotations

import json
from typing import Any
import httpx

from schemas import CookingTodoList, UserProfile, SubstitutionRecord, GroceryListItem, IngredientItem

async def _suggest_substitution(
    ingredient_name: str,
    current_price_paise: int,
    allergies: list[str],
    reason: str,
    api_key: str
) -> dict[str, Any] | None:
    """Helper function to call Gemini to find a substitute for a given ingredient."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"

    allergies_str = ", ".join(allergies) if allergies else "None"
    
    prompt = (
        f"The user needs a substitute for '{ingredient_name}' which currently costs {current_price_paise} paise. "
        f"Reason for substitution: {reason}.\n"
        f"Allergens to avoid: {allergies_str}.\n"
        "Provide a substitute ingredient suitable for cooking in an Indian kitchen (Kolkata region). "
        "The substitute MUST be cheaper if the reason is 'budget', and MUST NOT contain any of the listed allergens.\n"
        "Return a JSON object matching this schema:\n"
        "{\n"
        "  \"name\": \"string (name of the substitute ingredient)\",\n"
        "  \"estimated_price_paise\": \"integer (estimated price of the substitute in paise)\"\n"
        "}"
    )

    request_body = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2
        }
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            response = await client.post(url, json=request_body)
            if response.status_code == 200:
                response_data = response.json()
                text = response_data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)
        except Exception:
            return None
    return None


async def check_and_substitute(
    plan: CookingTodoList,
    profile: UserProfile,
    api_key: str
) -> CookingTodoList:
    """Run allergy checks and budget-based optimizations on the generated meal plan.

    1. Substitutes ingredients that violate allergies (always).
    2. Substitutes high-cost ingredients if total exceeds budget (up to 5 iterations).
    """
    # Create copies of plan parts to mutate
    breakfast = [m.model_copy(deep=True) for m in plan.breakfast]
    lunch = [m.model_copy(deep=True) for m in plan.lunch]
    dinner = [m.model_copy(deep=True) for m in plan.dinner]
    grocery_list = [g.model_copy(deep=True) for g in plan.grocery_list]
    substitutions_applied = list(plan.substitutions_applied)

    allergies_lower = [a.lower().strip() for a in profile.allergies]

    # Helper function to check if an ingredient contains/is any allergy
    def is_allergic(name: str) -> bool:
        name_lower = name.lower()
        for allergy in allergies_lower:
            if allergy in name_lower:
                return True
        return False

    # Helper function to apply a substitution across meals and consolidated list
    def apply_swap(orig_name: str, rep_name: str, rep_price_paise: int, orig_price_paise: int, reason: str):
        # 1. Update individual meals
        for meal in (breakfast + lunch + dinner):
            for ing in meal.ingredients:
                if ing.name.lower() == orig_name.lower():
                    # Calculate new ingredient price scaled down or estimated
                    # For simplicity, if we substitute, we scale the price proportionally or set estimate
                    ratio = rep_price_paise / max(1, orig_price_paise)
                    ing.estimated_price_paise = max(0, int(ing.estimated_price_paise * ratio))
                    ing.name = rep_name

        # 2. Update consolidated grocery list
        for g_item in grocery_list:
            if g_item.name.lower() == orig_name.lower():
                g_item.name = rep_name
                g_item.price_paise = rep_price_paise

        # 3. Add to substitutions applied
        savings = max(0, orig_price_paise - rep_price_paise)
        substitutions_applied.append(
            SubstitutionRecord(
                original_name=orig_name,
                original_price_paise=orig_price_paise,
                replacement_name=rep_name,
                replacement_price_paise=rep_price_paise,
                reason=reason,
                savings_paise=savings
            )
        )

    # ==========================================
    # Phase 1: Allergy-based substitutions
    # ==========================================
    unique_ingredients = {g.name: g.price_paise for g in grocery_list}
    for ing_name, price in list(unique_ingredients.items()):
        if is_allergic(ing_name):
            # Must substitute
            swap_result = await _suggest_substitution(
                ingredient_name=ing_name,
                current_price_paise=price,
                allergies=profile.allergies,
                reason="allergy",
                api_key=api_key
            )
            if swap_result and swap_result.get("name"):
                apply_swap(
                    orig_name=ing_name,
                    rep_name=swap_result["name"],
                    rep_price_paise=swap_result.get("estimated_price_paise", 0),
                    orig_price_paise=price,
                    reason="allergy"
                )

    # ==========================================
    # Phase 2: Budget-based optimizations
    # ==========================================
    max_iterations = 5
    for iteration in range(max_iterations):
        # Recalculate total cost
        total_cost = sum(g.price_paise for g in grocery_list)
        if total_cost <= profile.max_daily_budget_in_paise:
            break

        # Sort grocery list items to find the most expensive one that is NOT already substituted in this run
        # Exclude items already substituted to prevent infinite loops on the same item
        already_swapped = {s.replacement_name.lower() for s in substitutions_applied}
        candidates = [g for g in grocery_list if g.name.lower() not in already_swapped]
        if not candidates:
            break

        candidates.sort(key=lambda x: x.price_paise, reverse=True)
        target = candidates[0]

        # Call Gemini for a budget substitute
        swap_result = await _suggest_substitution(
            ingredient_name=target.name,
            current_price_paise=target.price_paise,
            allergies=profile.allergies,
            reason="budget",
            api_key=api_key
        )

        if swap_result and swap_result.get("name") and swap_result.get("estimated_price_paise", 0) < target.price_paise:
            apply_swap(
                orig_name=target.name,
                rep_name=swap_result["name"],
                rep_price_paise=swap_result["estimated_price_paise"],
                orig_price_paise=target.price_paise,
                reason="budget"
            )
        else:
            # If we couldn't find a cheaper substitute, mark it as done so we don't pick it again
            # We can do this by adding a dummy record or using the already_swapped logic
            already_swapped.add(target.name.lower())

    # Final recalculation
    total_cost = sum(g.price_paise for g in grocery_list)
    is_within = total_cost <= profile.max_daily_budget_in_paise

    return CookingTodoList(
        breakfast=breakfast,
        lunch=lunch,
        dinner=dinner,
        grocery_list=grocery_list,
        substitutions_applied=substitutions_applied,
        total_cost_paise=total_cost,
        budget_limit_paise=profile.max_daily_budget_in_paise,
        is_within_budget=is_within
    )

"""WebSocket voice routing proxying client audio to Gemini Live API."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from auth import verify_ws_token
from config import get_settings
from schemas import UserProfile, CookingTodoList
from gemini_ws import GeminiSession
from budget_engine import check_and_substitute
import httpx

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/voice", tags=["voice"])


async def _fetch_user_profile_for_ws(user_id: str, settings: Any) -> UserProfile:
    """Helper to fetch profile inside WebSocket scope without dependency injection."""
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
        except Exception:
            return UserProfile()

    if not profiles:
        return UserProfile()
    return UserProfile(**profiles[0])


async def _save_meal_plan_for_ws(
    user_id: str,
    context: str,
    final_plan: CookingTodoList,
    settings: Any
) -> dict[str, Any] | None:
    """Helper to save a generated meal plan inside WebSocket scope."""
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    db_row = {
        "user_id": user_id,
        "context": context,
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
            if response.status_code in (200, 201):
                return response.json()[0]
        except Exception as exc:
            logger.error(f"Failed to save meal plan in WS: {exc}")
    return None


@router.websocket("")
async def voice_websocket(websocket: WebSocket, token: str | None = None):
    """WebSocket endpoint that streams PCM audio chunks to Gemini Live API and

    streams back status transcripts and the final optimized CookingTodoList.
    """
    settings = get_settings()

    # 1. Authenticate WS connection
    if not token:
        # Fallback to query param inside the websocket headers/scope
        token = websocket.query_params.get("token")

    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing token")
        return

    try:
        user_claims = verify_ws_token(token)
        user_id = user_claims["sub"]
    except Exception as exc:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=f"Auth failed: {str(exc)}")
        return

    await websocket.accept()
    await websocket.send_json({"type": "status", "message": "Authenticated. Fetching profile..."})

    # 2. Fetch User Profile
    profile = await _fetch_user_profile_for_ws(user_id, settings)

    # 3. Create Gemini Session
    gemini_session = GeminiSession(settings.gemini_api_key, profile)
    try:
        await gemini_session.connect()
        await websocket.send_json({"type": "status", "message": "Connected to Gemini. Speak now..."})
    except Exception as exc:
        logger.error(f"Gemini connection failed: {exc}")
        await websocket.send_json({"type": "status", "message": "Failed to connect to Gemini API."})
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    # Keep track of accumulated content and tasks
    accumulated_text_parts = []
    user_context_str = "Voice Input Daily Planning"  # Default fallback context

    async def client_to_gemini():
        nonlocal user_context_str
        try:
            while True:
                msg = await websocket.receive_text()
                data = json.loads(msg)

                msg_type = data.get("type")
                if msg_type == "audio":
                    audio_b64 = data.get("data")
                    if audio_b64:
                        await gemini_session.send_audio(audio_b64)
                elif msg_type == "text":
                    content = data.get("content", "")
                    user_context_str = content
                    await gemini_session.send_text(content)
        except WebSocketDisconnect:
            logger.info("Client disconnected from voice WebSocket")
        except Exception as e:
            logger.error(f"Error in client_to_gemini: {e}")

    async def gemini_to_client():
        try:
            async for response in gemini_session.receive():
                # ServerContent contains model's output turn
                server_content = response.get("serverContent")
                if server_content:
                    model_turn = server_content.get("modelTurn")
                    if model_turn:
                        parts = model_turn.get("parts", [])
                        for part in parts:
                            text = part.get("text")
                            if text:
                                accumulated_text_parts.append(text)
                                # Send text chunk to client as transcription update
                                await websocket.send_json({"type": "transcript", "text": text})

                    # If turn is completed, parse and validate the accumulated JSON text
                    if server_content.get("turnComplete"):
                        await websocket.send_json({"type": "status", "message": "Meal plan generated. Optimizing budget..."})
                        
                        full_text = "".join(accumulated_text_parts)
                        accumulated_text_parts.clear()  # reset for any future turns

                        try:
                            plan_data = json.loads(full_text)
                            initial_plan = CookingTodoList(**plan_data)
                        except Exception as exc:
                            logger.error(f"Failed to parse Gemini output: {exc}. Output was: {full_text}")
                            await websocket.send_json({"type": "status", "message": "Error parsing generated meal plan."})
                            continue

                        # Run the budget engine
                        final_plan = await check_and_substitute(initial_plan, profile, settings.gemini_api_key)

                        # Save meal plan to Supabase
                        saved_row = await _save_meal_plan_for_ws(
                            user_id=user_id,
                            context=user_context_str,
                            final_plan=final_plan,
                            settings=settings
                        )

                        response_payload = final_plan.model_dump()
                        if saved_row:
                            response_payload["id"] = str(saved_row["id"])
                            response_payload["created_at"] = saved_row["created_at"]

                        await websocket.send_json({"type": "meal_plan", "data": response_payload})
                        await websocket.send_json({"type": "status", "message": "Success! Daily plan saved."})

        except WebSocketDisconnect:
            logger.info("Gemini to client proxy stopped due to client disconnect")
        except Exception as e:
            logger.error(f"Error in gemini_to_client: {e}")
            await websocket.send_json({"type": "status", "message": f"Gemini stream error: {str(e)}"})

    # Run tasks concurrently
    try:
        await asyncio.gather(
            client_to_gemini(),
            gemini_to_client()
        )
    finally:
        await gemini_session.close()
        try:
            await websocket.close()
        except Exception:
            pass

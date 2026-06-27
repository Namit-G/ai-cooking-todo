"""Gemini Multimodal Live API WebSocket session proxy."""

from __future__ import annotations

import base64
import json
import logging
from typing import AsyncGenerator
import websockets
from websockets.exceptions import ConnectionClosed

from config import get_settings
from schemas import UserProfile

logger = logging.getLogger(__name__)


class GeminiSession:
    """Manages a stateful WebSocket connection to the Gemini Multimodal Live API."""

    def __init__(self, api_key: str, profile: UserProfile):
        self.api_key = api_key
        self.profile = profile
        self.ws: websockets.WebSocketClientProtocol | None = None
        self.model = "models/gemini-2.0-flash-exp"  # Standard Live API model
        self.settings = get_settings()

    async def connect(self) -> None:
        """Establish the WebSocket connection to the Gemini GenerativeService."""
        url = (
            "wss://generativelanguage.googleapis.com/ws/"
            "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
            f"?key={self.api_key}"
        )
        logger.info("Connecting to Gemini Multimodal Live API WebSocket...")
        self.ws = await websockets.connect(url)
        logger.info("Connected to Gemini Live WebSocket. Sending setup...")
        await self.send_setup()

    async def send_setup(self) -> None:
        """Send the initial setup configuration containing system instructions and schema."""
        if not self.ws:
            raise RuntimeError("WebSocket is not connected")

        allergies_str = ", ".join(self.profile.allergies) if self.profile.allergies else "None"
        dietary_str = ", ".join(self.profile.dietary_preferences) if self.profile.dietary_preferences else "Standard/No restriction"

        system_instruction = (
            "You are an elite voice-controlled cooking assistant. "
            "The user will describe their day, time limits, or preferences via voice. "
            "Analyze their requirements, then generate a structured daily meal plan "
            "(Breakfast, Lunch, Dinner) and a consolidated, deduplicated grocery list.\n"
            "Strictly follow these rules:\n"
            f"1. Scale all recipes to {self.profile.default_servings} servings.\n"
            f"2. Strictly avoid these allergens: {allergies_str}.\n"
            f"3. Strictly adhere to these dietary preferences: {dietary_str}.\n"
            "4. Estimate ingredient costs realistically based on the Indian market (Kolkata region) in paise (integers). "
            "For example, ₹250 -> 25000, ₹10 -> 1000. Never use floats.\n"
            "5. The output must strictly be a JSON object matching the requested schema. "
            "Include 'is_within_budget' and 'total_cost_paise'. The budget engine will handle optimization later."
        )

        from gemini_text import COOKING_TODO_LIST_SCHEMA

        setup_message = {
            "setup": {
                "model": self.model,
                "generationConfig": {
                    "responseModalities": ["TEXT"],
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
        }

        await self.ws.send(json.dumps(setup_message))

    async def send_audio(self, pcm_data_base64: str) -> None:
        """Stream a base64-encoded chunk of 16kHz mono 16-bit PCM audio."""
        if not self.ws:
            raise RuntimeError("WebSocket is not connected")

        audio_message = {
            "realtimeInput": {
                "mediaChunks": [
                    {
                        "mimeType": "audio/pcm;rate=16000",
                        "data": pcm_data_base64
                    }
                ]
            }
        }
        await self.ws.send(json.dumps(audio_message))

    async def send_text(self, text: str) -> None:
        """Send a text prompt to the active session."""
        if not self.ws:
            raise RuntimeError("WebSocket is not connected")

        text_message = {
            "clientContent": {
                "turns": [
                    {
                        "role": "user",
                        "parts": [
                            {"text": text}
                        ]
                    }
                ],
                "turnComplete": True
            }
        }
        await self.ws.send(json.dumps(text_message))

    async def receive(self) -> AsyncGenerator[dict[str, Any], None]:
        """Generator that yields incoming messages from the Gemini WebSocket."""
        if not self.ws:
            raise RuntimeError("WebSocket is not connected")

        try:
            async for message in self.ws:
                data = json.loads(message)
                yield data
        except ConnectionClosed:
            logger.info("Gemini Live API connection closed by remote host")
        except Exception as exc:
            logger.error(f"Error receiving from Gemini Live API: {exc}")
            raise

    async def close(self) -> None:
        """Close the WebSocket connection."""
        if self.ws:
            await self.ws.close()
            self.ws = None
            logger.info("Gemini Live WebSocket session closed")

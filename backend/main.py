"""FastAPI Application entry point."""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler

from config import get_settings
from rate_limiter import limiter
from routers import profiles, meal_plans, voice

# Setup logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Log startup and shutdown event triggers."""
    logger.info("Starting AI Cooking To-Do List Backend...")
    # Verify critical environment variables
    try:
        settings = get_settings()
        logger.info("Configuration loaded successfully.")
    except Exception as exc:
        logger.error(f"Failed to load settings from environment: {exc}")

    yield

    logger.info("Shutting down AI Cooking To-Do List Backend...")


app = FastAPI(
    title="AI Cooking To-Do List API",
    description="Backend service for structured meal planning, voice AI, and budget optimization.",
    version="1.0.0",
    lifespan=lifespan,
)

# Attach slowapi rate limiter instance
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Middleware setup
# Allow local Next.js server and any Vercel deployments
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex="https://.*\\.vercel\\.app",  # Matches any sub-domain deployment on Vercel
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(profiles.router)
app.include_router(meal_plans.router)
app.include_router(voice.router)


@app.get("/")
async def health_check():
    """Service health check endpoint."""
    return {"status": "ok", "version": "1.0.0"}

"""
main.py — FastAPI Application Entrypoint for CivicLens AI.

Responsibilities:
  - CORS middleware configuration
  - Static file serving (/static)
  - Jinja2 template rendering for 4 frontend pages
  - API router registration
  - DB init on startup via lifespan event
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.database import DatabaseManager
from app.routers import (
    admin_router,
    analytics_router,
    citizen_router,
    auth_router,
)
from app.services.auth_service import get_current_user_or_none
from app.models import AdminUser, Citizen


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Lifespan: startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Startup:
      1. Create all database tables (idempotent)
      2. Warm up the AI service registry (lazy model loading)
    """
    logger.info("CivicLens AI starting up…")
    DatabaseManager.init_db()
    logger.info("Database initialised")

    # Warm AI registry (loads models in background thread pool if available)
    from app.services.ai_engine import AIServiceRegistry
    AIServiceRegistry.get()
    logger.info("AI services registered")

    yield
    logger.info("CivicLens AI shutting down")


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="CivicLens AI — Municipal Complaint Management System",
    description=(
        "Production-grade AI-powered civic complaint portal with real-time "
        "NLP classification, computer vision evidence verification, "
        "vector-based duplicate detection, and statistical analytics engine."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# CORS Middleware
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten to specific origins in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Static Files & Templates
# ---------------------------------------------------------------------------

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static",
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# ---------------------------------------------------------------------------
# API Routers
# ---------------------------------------------------------------------------

app.include_router(auth_router.router)
app.include_router(citizen_router.router)
app.include_router(admin_router.router)
app.include_router(analytics_router.router)


# ---------------------------------------------------------------------------
# Login Page
# ---------------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_page(request: Request) -> HTMLResponse:
    """Login / Register page — redirects authenticated users to their dashboard."""
    from app.database import DatabaseManager
    with DatabaseManager.get_session() as db:
        user = get_current_user_or_none(request, db)
    if user:
        if isinstance(user, AdminUser):
            return RedirectResponse(url="/admin", status_code=302)
        return RedirectResponse(url="/", status_code=302)
    return templates.TemplateResponse(request, "login.html")


# ---------------------------------------------------------------------------
# HTML Page Routes (Seamless Guest & Auth Jinja2 Template Rendering)
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def citizen_portal(request: Request) -> HTMLResponse:
    """Citizen Complaint Portal — main complaint submission page."""
    return templates.TemplateResponse(request, "index.html")


@app.get("/track", response_class=HTMLResponse, include_in_schema=False)
async def tracking_dashboard(request: Request) -> HTMLResponse:
    """Citizen Tracking & History Dashboard."""
    return templates.TemplateResponse(request, "track.html")


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin_command_center(request: Request) -> HTMLResponse:
    """Admin Command Center — municipal operator view."""
    return templates.TemplateResponse(request, "admin.html")


@app.get("/analytics", response_class=HTMLResponse, include_in_schema=False)
async def analytics_dashboard(request: Request) -> HTMLResponse:
    """Statistical & Analytics Dashboard."""
    return templates.TemplateResponse(request, "analytics.html")


@app.get("/assistant", include_in_schema=False)
async def assistant_removed() -> RedirectResponse:
    """Legacy route — AI Assistant was removed from this project."""
    return RedirectResponse(url="/admin", status_code=302)


# ---------------------------------------------------------------------------
# Health Check
# ---------------------------------------------------------------------------

@app.get("/health", tags=["System"])
async def health_check() -> dict:
    """Simple health probe for container/uptime monitoring."""
    return {"status": "healthy", "service": "CivicLens AI", "version": "1.0.0"}

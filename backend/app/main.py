"""
OSA Predictive Solution – FastAPI Application Entry Point
=========================================================

Architecture decisions
----------------------
* Models are loaded **once** at startup via the `lifespan` context manager.
  This eliminates the per-request loading bug and ensures warm inference.
* CORS is configured via `.env` so both the local React dev-server (5173)
  and any mobile app origin can be whitelisted without code changes.
* Every unhandled exception returns a structured JSON body
  ``{ "error": str, "detail": str, "code": int }`` instead of a raw 500.
* WebSocket `/ws/stream` is registered here and delegates to the
  timeseries router which manages the sliding-window logic.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.routes import explain, predict, timeseries
<<<<<<< Updated upstream
from app.routes import physiological_routes, physiological_ws, ippg_routes
=======
from app.routes import physiological_routes, physiological_ws
from app.routes import actigraphy_routes
>>>>>>> Stashed changes
from app.services.model_loader import ModelRegistry

# ─── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ─── Lifespan ───────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load all ML models once at startup; release on shutdown."""
    logger.info("🚀 OSA backend starting – loading models…")
    ModelRegistry.load_all()
    logger.info("✅ Models loaded – ready to serve")
    yield
    logger.info("🛑 OSA backend shutting down")


# ─── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="OSA Predictive Solution API",
    description=(
        "Production-grade backend for Obstructive Sleep Apnea risk prediction. "
        "Exposes static (XGBoost), time-series, and fused prediction endpoints "
        "together with SHAP-based explainability and a real-time WebSocket stream."
    ),
    version=settings.model_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# ─── CORS ────────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow any mobile device IP on local WiFi
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Global exception handler ────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a structured JSON error body for any unhandled exception."""
    logger.exception("Unhandled exception on %s %s", request.method, request.url)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": type(exc).__name__,
            "detail": str(exc),
            "code": status.HTTP_500_INTERNAL_SERVER_ERROR,
        },
    )


# ─── Routers ─────────────────────────────────────────────────────────────────────
app.include_router(predict.router, prefix="/api/v1", tags=["Prediction"])
app.include_router(timeseries.router, prefix="/api/v1", tags=["Time-Series"])
app.include_router(explain.router, prefix="/api/v1", tags=["Explainability"])
<<<<<<< Updated upstream
app.include_router(ippg_routes.router, tags=["IPPG"])
=======
app.include_router(actigraphy_routes.router, prefix="/api/v1", tags=["Actigraphy"])
app.include_router(physiological_routes.router, prefix="/api/v1", tags=["Physiological"])
app.include_router(physiological_ws.router, tags=["Physiological WS"])
>>>>>>> Stashed changes


# ─── Health check ────────────────────────────────────────────────────────────────
@app.get("/api/health", tags=["System"])
async def health() -> dict[str, str]:
    """Liveness probe – returns 200 when the server is up and models are loaded."""
    registry_status = ModelRegistry.status()
    return {"status": "ok", "models": registry_status, "version": settings.model_version}

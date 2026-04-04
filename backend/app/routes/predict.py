"""
Static & Final Prediction Routes
==================================
Endpoints
---------
POST /predict-static
    Run the XGBoost model on a structured health profile.

POST /predict-final
    Run both models, then fuse with the sigmoid combiner.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from app.schemas.request_models import FinalPredictionRequest, StaticPredictionRequest
from app.schemas.response_models import (
    ErrorResponse,
    FinalPredictionResponse,
    StaticPredictionResponse,
)
from app.services.fusion_service import fuse
from app.services.prediction_service import run_static_prediction, run_ts_prediction

logger = logging.getLogger(__name__)
router = APIRouter()


def _structured_error(exc: Exception, code: int) -> JSONResponse:
    """Return a RFC 7807-inspired JSON error body."""
    return JSONResponse(
        status_code=code,
        content=ErrorResponse(
            error=type(exc).__name__,
            detail=str(exc),
            code=code,
        ).model_dump(),
    )


# ─── POST /predict-static ──────────────────────────────────────────────────────

@router.post(
    "/predict-static",
    response_model=StaticPredictionResponse,
    summary="Static OSA risk prediction (XGBoost)",
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def predict_static(body: StaticPredictionRequest) -> StaticPredictionResponse:
    """Run the XGBoost tabular model on a structured health profile.

    The response includes:
    * ``static_risk`` – raw model probability
    * ``risk_score``  – 0-100 percentage for the UI ring component
    * ``risk_level``  – 'high' | 'moderate' | 'low'
    * ``feature_importance`` – list for the bar chart
    * ``explanation`` – narrative text for the prediction card
    """
    try:
        raw: Dict[str, Any] = body.model_dump()
        return run_static_prediction(raw)
    except (KeyError, ValueError) as exc:
        logger.warning("Static prediction validation error: %s", exc)
        return _structured_error(exc, status.HTTP_422_UNPROCESSABLE_ENTITY)
    except RuntimeError as exc:
        logger.error("Static prediction runtime error: %s", exc)
        return _structured_error(exc, status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as exc:
        logger.exception("Unexpected error in predict_static")
        return _structured_error(exc, status.HTTP_500_INTERNAL_SERVER_ERROR)


# ─── POST /predict-final ──────────────────────────────────────────────────────

@router.post(
    "/predict-final",
    response_model=FinalPredictionResponse,
    summary="Fused OSA risk prediction (static + time-series)",
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def predict_final(body: FinalPredictionRequest) -> FinalPredictionResponse:
    """Run both models and combine their scores with sigmoid fusion.

    Accepts optional ``fusion_w1`` / ``fusion_w2`` / ``fusion_bias`` overrides
    for per-patient calibration or A/B experiments.
    """
    try:
        # ── Static branch ──────────────────────────────────────────────────
        static_raw: Dict[str, Any] = body.model_dump(
            exclude={"timeseries", "fusion_w1", "fusion_w2", "fusion_bias"}
        )
        static_result = run_static_prediction(static_raw)

        # ── Time-series branch ─────────────────────────────────────────────
        ts_frames = [f.model_dump() for f in body.timeseries]
        ts_result = run_ts_prediction(ts_frames)

        # ── Fusion ─────────────────────────────────────────────────────────
        return fuse(
            static_risk=static_result.static_risk,
            ts_risk=ts_result.ts_risk,
            w1=body.fusion_w1,
            w2=body.fusion_w2,
            bias=body.fusion_bias,
        )

    except (KeyError, ValueError) as exc:
        logger.warning("Final prediction validation error: %s", exc)
        return _structured_error(exc, status.HTTP_422_UNPROCESSABLE_ENTITY)
    except RuntimeError as exc:
        logger.error("Final prediction runtime error: %s", exc)
        return _structured_error(exc, status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as exc:
        logger.exception("Unexpected error in predict_final")
        return _structured_error(exc, status.HTTP_500_INTERNAL_SERVER_ERROR)

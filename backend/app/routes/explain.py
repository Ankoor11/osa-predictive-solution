"""
Explainability Route
=====================
GET /explain
    Returns SHAP values for the static model (if SHAP is installed and the
    model supports it) and falls back to raw feature importances otherwise.

GET /explain/ts
    Returns feature importance for the time-series model (if available).

Design
------
* SHAP computation is deferred to request time because it requires a
  representative background dataset.  For production, pre-computing SHAP
  values on the training set and caching the results would be preferable.
* We catch ``ImportError`` gracefully so the rest of the API keeps working
  even if the ``shap`` package is not installed.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.schemas.response_models import (
    ErrorResponse,
    ExplainResponse,
    FeatureImportanceItem,
    ShapValue,
)
from app.services.model_loader import ModelRegistry

logger = logging.getLogger(__name__)
router = APIRouter()


def _structured_error(exc: Exception, code: int) -> JSONResponse:
    return JSONResponse(
        status_code=code,
        content=ErrorResponse(
            error=type(exc).__name__,
            detail=str(exc),
            code=code,
        ).model_dump(),
    )


def _metadata_feature_importance() -> List[FeatureImportanceItem]:
    """Build feature importance list from stored model metadata."""
    metadata: Dict[str, Any] = ModelRegistry.get_static_metadata()
    raw = metadata.get("feature_importance", [])
    if not raw:
        return []

    importances = [r["importance"] for r in raw]
    median_imp = (
        sorted(importances)[len(importances) // 2] if importances else 0.0
    )
    return [
        FeatureImportanceItem(
            feature=r["feature"],
            importance=round(r["importance"], 6),
            direction="risk" if r["importance"] >= median_imp else "protective",
        )
        for r in sorted(raw, key=lambda x: x["importance"], reverse=True)
    ]


def _ts_feature_importance() -> Optional[List[FeatureImportanceItem]]:
    """Extract feature importance from the TS model if available."""
    ts_model = ModelRegistry.get_ts_model()
    ts_cols = ModelRegistry.get_ts_feature_cols()
    if ts_model is None or ts_cols is None:
        return None

    if hasattr(ts_model, "feature_importances_"):
        fi = ts_model.feature_importances_
        pairs = sorted(
            zip(ts_cols, fi), key=lambda x: x[1], reverse=True
        )
        median_fi = sorted(fi)[len(fi) // 2] if len(fi) else 0.0
        return [
            FeatureImportanceItem(
                feature=feat,
                importance=round(float(imp), 6),
                direction="risk" if imp >= median_fi else "protective",
            )
            for feat, imp in pairs[:30]  # top-30 for readability
        ]
    return None


def _compute_shap(sample: Optional[Dict[str, Any]] = None) -> Optional[List[ShapValue]]:
    """Attempt to compute SHAP values for a sample or a default mean sample.

    Returns ``None`` if SHAP is unavailable or the model doesn't support it.
    """
    try:
        import shap  # optional dependency
        import numpy as np
        from app.services.preprocessing import preprocess_static
        from app.services.model_loader import ModelRegistry

        model = ModelRegistry.get_static_model()
        metadata = ModelRegistry.get_static_metadata()

        # Use provided sample or construct a neutral representative sample
        if sample is None:
            from app.schemas.request_models import StaticPredictionRequest
            sample = {
                "bmi": 27.5,
                "age_years": 45,
                "gender": "Male",
                "snoring_frequency_nights_per_week": 4,
                "sleep_duration_hours": 6.5,
                "smoking_status": "Never",
                "smoking_intensity_cigarettes_per_day": 0,
                "alcohol_frequency": "Occasionally",
                "alcohol_drinks_per_week": 3,
                "exercise_days_per_week": 2,
                "exercise_duration_minutes": 30,
            }

        X = preprocess_static(sample)
        feature_names: List[str] = metadata.get(
            "feature_names",
            [f"feature_{i}" for i in range(X.shape[1])],
        )

        explainer = shap.TreeExplainer(model)
        shap_vals = explainer.shap_values(X)

        # For binary classifiers, shap_values may be a list [neg_class, pos_class]
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[-1]  # positive (high-risk) class

        shap_row = shap_vals[0]  # first (only) sample
        input_row = X[0]

        result: List[ShapValue] = []
        for feat, sv, fv in zip(feature_names, shap_row, input_row):
            result.append(
                ShapValue(
                    feature=feat,
                    value=round(float(fv), 4),
                    shap=round(float(sv), 6),
                    direction="risk" if sv > 0 else "protective",
                )
            )
        return sorted(result, key=lambda x: abs(x.shap), reverse=True)

    except ImportError:
        logger.info("shap package not installed – skipping SHAP computation")
        return None
    except Exception as exc:
        logger.warning("SHAP computation failed: %s", exc)
        return None


# ─── GET /explain ─────────────────────────────────────────────────────────────

@router.get(
    "/explain",
    response_model=ExplainResponse,
    summary="Feature importance and SHAP explainability",
    responses={503: {"model": ErrorResponse}},
)
async def explain(
    include_shap: bool = Query(
        default=True,
        description="Set to false to skip SHAP computation (faster response)",
    ),
) -> ExplainResponse:
    """Return feature importances for both models and optional SHAP values.

    SHAP values are computed on a default representative patient profile if
    no specific patient context is provided.  Pass ``include_shap=false`` for
    a lightweight response containing only stored importances.
    """
    try:
        fi = _metadata_feature_importance()
        shap_values = _compute_shap() if include_shap else None
        ts_fi = _ts_feature_importance()

        note = ""
        if shap_values is None and include_shap:
            note = (
                "SHAP values unavailable (package not installed or model incompatible). "
                "Showing stored training-time feature importances instead."
            )

        return ExplainResponse(
            static_feature_importance=fi,
            shap_values=shap_values,
            ts_feature_importance=ts_fi,
            model_version=settings.model_version,
            note=note,
        )

    except RuntimeError as exc:
        return _structured_error(exc, status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as exc:
        logger.exception("Unexpected error in explain")
        return _structured_error(exc, status.HTTP_500_INTERNAL_SERVER_ERROR)

"""
Prediction Service
==================
Business logic for running the static (XGBoost) and time-series models.
Completely decoupled from HTTP – routes call these helpers, making the logic
easy to test in isolation.

Functions
---------
* ``run_static_prediction`` – XGBoost inference on tabular health data.
* ``run_ts_prediction``     – Feature extraction + TS model inference.
* ``_risk_label``           – Maps probability → human-readable risk level.
* ``_build_feature_importance`` – Formats model importances for the UI.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import settings
from app.schemas.response_models import (
    ExtractedFeatures,
    FeatureImportanceItem,
    StaticPredictionResponse,
    TimeSeriesPredictionResponse,
)
from app.services.model_loader import ModelRegistry
from app.services.preprocessing import preprocess_static, preprocess_timeseries_row
from app.utils.feature_extraction import (
    aggregate_window_features,
    extract_window_features,
)

logger = logging.getLogger(__name__)


# ─── Helpers ────────────────────────────────────────────────────────────────────

def _risk_level(prob: float) -> str:
    """Convert a probability [0, 1] to a three-tier risk label."""
    if prob >= 0.65:
        return "high"
    if prob >= 0.35:
        return "moderate"
    return "low"


def _build_feature_importance(
    metadata: Dict[str, Any],
) -> List[FeatureImportanceItem]:
    """Build a UI-ready feature importance list from model metadata.

    Features with importance above the median are flagged as 'risk';
    others as 'protective'.  This is a heuristic – SHAP gives the true
    directional impact (see ``explain.py``).
    """
    raw = metadata.get("feature_importance", [])
    if not raw:
        return []

    importances = [r["importance"] for r in raw]
    median_imp = float(np.median(importances))

    return [
        FeatureImportanceItem(
            feature=r["feature"],
            importance=r["importance"],
            direction="risk" if r["importance"] >= median_imp else "protective",
        )
        for r in sorted(raw, key=lambda x: x["importance"], reverse=True)
    ]


def _explanation_text(prob: float, level: str, top_feature: str) -> str:
    """Generate a short narrative for the UI risk card."""
    if level == "high":
        return (
            f"Your profile indicates a high OSA risk ({prob * 100:.1f}%). "
            f"The most influential factor is '{top_feature}'. "
            "We strongly recommend a sleep study consultation."
        )
    if level == "moderate":
        return (
            f"Your profile suggests a moderate OSA risk ({prob * 100:.1f}%). "
            f"'{top_feature}' is the primary contributor. "
            "Consider discussing your symptoms with a healthcare provider."
        )
    return (
        f"Your profile indicates a low OSA risk ({prob * 100:.1f}%). "
        "Continue maintaining healthy lifestyle habits."
    )


# ─── Static Prediction ─────────────────────────────────────────────────────────

def run_static_prediction(raw: Dict[str, Any]) -> StaticPredictionResponse:
    """Run the XGBoost static model on a preprocessed request dict.

    Parameters
    ----------
    raw:
        Validated request dict (from ``StaticPredictionRequest.model_dump()``).

    Returns
    -------
    StaticPredictionResponse
    """
    model = ModelRegistry.get_static_model()
    metadata = ModelRegistry.get_static_metadata()

    X = preprocess_static(raw)

    # XGBoost sklearn wrapper exposes predict_proba
    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(X)[0]  # shape (n_classes,)
        # Class order from metadata: ["High Risk", "Low Risk"] OR ["Low Risk", "High Risk"]
        target_classes: List[str] = metadata.get("target_classes", [])
        if target_classes and target_classes[0].lower().startswith("high"):
            # Class 0 = High Risk
            high_risk_prob = float(proba[0])
        else:
            # Class 0 = Low Risk → High Risk is class 1
            high_risk_prob = float(proba[-1])
    else:
        # Native XGBoost Booster (DMatrix-based predict)
        import xgboost as xgb  # local import to avoid circular
        dmatrix = xgb.DMatrix(X)
        raw_score = float(model.predict(dmatrix)[0])
        high_risk_prob = raw_score  # assume it returns a probability

    level = _risk_level(high_risk_prob)
    risk_label = "High Risk" if high_risk_prob >= 0.5 else "Low Risk"
    fi = _build_feature_importance(metadata)
    top_feat = fi[0].feature if fi else "unknown"

    logger.info("Static prediction: prob=%.4f level=%s", high_risk_prob, level)

    return StaticPredictionResponse(
        static_risk=round(high_risk_prob, 4),
        risk_score=round(high_risk_prob * 100, 1),
        risk_level=level,
        risk_label=risk_label,
        model_version=settings.model_version,
        feature_importance=[item.model_dump() for item in fi],
        explanation=_explanation_text(high_risk_prob, level, top_feat),
    )


# ─── Time-Series Prediction ────────────────────────────────────────────────────

def _sliding_windows(
    frames: List[Dict[str, Any]],
    window_size: int,
    step: int,
) -> List[List[Dict[str, Any]]]:
    """Split ``frames`` into overlapping windows.

    Parameters
    ----------
    frames:
        Ordered list of frame dicts with numeric signal fields.
    window_size:
        Number of frames per window.
    step:
        Number of frames to advance between successive windows.

    Returns
    -------
    List of frame sublists, each of length ``window_size``.
    """
    windows: List[List[Dict[str, Any]]] = []
    n = len(frames)
    start = 0
    while start + window_size <= n:
        windows.append(frames[start : start + window_size])
        start += step
    # Always include the last partial window if any frames remain
    if start < n and n - start >= max(1, window_size // 4):
        windows.append(frames[start:n])
    return windows if windows else [frames]


def run_ts_prediction(
    frames: List[Dict[str, Any]],
    *,
    spike_threshold: float = settings.hr_spike_threshold,
) -> TimeSeriesPredictionResponse:
    """Extract features from raw frames and run the TS model.

    If no TS model is loaded, falls back to a heuristic score based on
    extracted features (mean HR elevation, low RMSSD, high spikes).

    Parameters
    ----------
    frames:
        List of raw frame dicts with keys:
        heart_rate, rr_interval, accel_x, accel_y, accel_z[, timestamp].
    spike_threshold:
        HR value above which a sample is counted as a spike.

    Returns
    -------
    TimeSeriesPredictionResponse
    """
    windows = _sliding_windows(
        frames,
        window_size=settings.window_size,
        step=settings.window_step,
    )

    window_features: List[Dict[str, float]] = []
    for win in windows:
        try:
            feats = extract_window_features(
                heart_rates=[f["heart_rate"] for f in win],
                rr_intervals=[f["rr_interval"] for f in win],
                accel_x=[f.get("accel_x", 0.0) for f in win],
                accel_y=[f.get("accel_y", 0.0) for f in win],
                accel_z=[f.get("accel_z", 9.81) for f in win],
                spike_threshold=spike_threshold,
            )
            window_features.append(feats)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Window feature extraction failed: %s – skipping window", exc)

    if not window_features:
        raise ValueError("No valid windows could be extracted from the provided data")

    aggregated = aggregate_window_features(window_features)

    # ── Inference ─────────────────────────────────────────────────────────────
    ts_model = ModelRegistry.get_ts_model()
    ts_feature_cols = ModelRegistry.get_ts_feature_cols()

    if ts_model is not None:
        X_ts = preprocess_timeseries_row(aggregated, ts_feature_cols)
        if hasattr(ts_model, "predict_proba"):
            proba = ts_model.predict_proba(X_ts)[0]
            ts_prob = float(proba[-1])  # assume last class = high risk
        else:
            ts_prob = float(ts_model.predict(X_ts)[0])
    else:
        # Heuristic fallback when no TS model is trained yet
        ts_prob = _heuristic_ts_score(aggregated)

    level = _risk_level(ts_prob)

    extracted_features = ExtractedFeatures(
        mean_hr=round(aggregated.get("mean_hr", 0.0), 2),
        std_hr=round(aggregated.get("std_hr", 0.0), 2),
        min_hr=round(aggregated.get("hr_min", 0.0), 2),
        max_hr=round(aggregated.get("hr_max", 0.0), 2),
        rmssd=round(aggregated.get("rmssd", 0.0), 2),
        sdnn=round(aggregated.get("sdnn", 0.0), 2),
        pnn50=round(aggregated.get("pnn50", 0.0), 4),
        movement_intensity=round(aggregated.get("movement_intensity", 0.0), 4),
        movement_variance=round(aggregated.get("movement_variance", 0.0), 4),
        spikes_count=int(aggregated.get("spikes_count", 0)),
        window_count=len(window_features),
    )

    logger.info(
        "TS prediction: prob=%.4f level=%s windows=%d",
        ts_prob, level, len(window_features),
    )

    # ── Insights ──────────────────────────────────────────────────────────────
    insights: List[str] = []
    if extracted_features.mean_hr > 85:
        insights.append("Elevated mean heart rate detected during sleep window.")
    if extracted_features.rmssd < 20:
        insights.append("Low heart rate variability (RMSSD) suggest sympathetic dominance.")
    if extracted_features.spikes_count > 8:
        insights.append("Frequent heart rate spikes detected – potential arousal events.")
    if not insights and level == "low":
        insights.append("Biological signals appear stable and within healthy ranges.")
    elif not insights:
         insights.append("Moderate physiological variability detected.")

    return TimeSeriesPredictionResponse(
        ts_risk=round(ts_prob, 4),
        risk_score=round(ts_prob * 100, 1),
        risk_level=level,
        features=extracted_features,
        insights=insights,
        window_count=len(window_features),
        model_version=settings.model_version,
    )


def _heuristic_ts_score(agg: Dict[str, float]) -> float:
    """Estimate OSA risk from extracted features when no model is available.

    Uses clinically inspired heuristics:
    - High mean HR (> 75) → increased risk
    - Low RMSSD (< 20 ms) → increased risk (low parasympathetic activity)
    - HR spikes → increased risk
    """
    score = 0.3  # baseline
    mean_hr = agg.get("mean_hr", 70.0)
    rmssd = agg.get("rmssd", 30.0)
    spikes = agg.get("spikes_count", 0)

    if mean_hr > 85:
        score += 0.20
    elif mean_hr > 75:
        score += 0.10

    if rmssd < 15:
        score += 0.25
    elif rmssd < 25:
        score += 0.12

    if spikes > 10:
        score += 0.15
    elif spikes > 5:
        score += 0.07

    return min(max(score, 0.0), 1.0)

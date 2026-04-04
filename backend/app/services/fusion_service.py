"""
Sigmoid Fusion Service
=======================
Combines the static model score and the time-series model score into a
single final risk probability using a sigmoid function:

    final_risk = sigmoid(w1 * static_pred + w2 * ts_pred + b)

Default weights (``w1=0.6, w2=0.4, b=0``) can be overridden per-request
for A/B testing or per-patient calibration.

The sigmoid squashes the weighted sum to ``[0, 1]`` even if individual
model scores are already in that range — this is intentional because:
1. It makes the bias term ``b`` have a meaningful, consistent effect.
2. It allows future models to return logits rather than probabilities.
"""

from __future__ import annotations

import logging
import math
from typing import Dict, Optional, Tuple

from app.core.config import settings
from app.schemas.response_models import FinalPredictionResponse

logger = logging.getLogger(__name__)


def _sigmoid(x: float) -> float:
    """Numerically stable sigmoid function."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    exp_x = math.exp(x)
    return exp_x / (1.0 + exp_x)


def _risk_level(prob: float) -> str:
    if prob >= 0.65:
        return "high"
    if prob >= 0.35:
        return "moderate"
    return "low"


def fuse(
    static_risk: float,
    ts_risk: float,
    *,
    w1: Optional[float] = None,
    w2: Optional[float] = None,
    bias: Optional[float] = None,
) -> FinalPredictionResponse:
    """Compute the sigmoid-fused final OSA risk score.

    Parameters
    ----------
    static_risk:
        Raw probability from the XGBoost static model, in [0, 1].
    ts_risk:
        Raw probability from the time-series model, in [0, 1].
    w1:
        Weight for the static model.  Defaults to ``settings.fusion_w1``.
    w2:
        Weight for the time-series model.  Defaults to ``settings.fusion_w2``.
    bias:
        Additive bias term.  Defaults to ``settings.fusion_bias``.

    Returns
    -------
    FinalPredictionResponse
    """
    _w1 = w1 if w1 is not None else settings.fusion_w1
    _w2 = w2 if w2 is not None else settings.fusion_w2
    _b = bias if bias is not None else settings.fusion_bias

    logit = _w1 * static_risk + _w2 * ts_risk + _b
    final = _sigmoid(logit)

    # Contribution as fraction of total weighted input
    total_weighted = abs(_w1 * static_risk) + abs(_w2 * ts_risk) + 1e-9
    static_contribution = round(abs(_w1 * static_risk) / total_weighted, 4)
    ts_contribution = round(abs(_w2 * ts_risk) / total_weighted, 4)

    level = _risk_level(final)
    risk_label = "High Risk" if final >= 0.5 else "Low Risk"

    logger.info(
        "Fusion: static=%.4f ts=%.4f w1=%.2f w2=%.2f b=%.2f → final=%.4f (%s)",
        static_risk, ts_risk, _w1, _w2, _b, final, level,
    )

    return FinalPredictionResponse(
        final_risk=round(final, 4),
        risk_score=round(final * 100, 1),
        risk_level=level,
        risk_label=risk_label,
        static_risk=round(static_risk, 4),
        ts_risk=round(ts_risk, 4),
        static_contribution=static_contribution,
        ts_contribution=ts_contribution,
        fusion_weights={"w1": _w1, "w2": _w2, "bias": _b},
        model_version=settings.model_version,
    )

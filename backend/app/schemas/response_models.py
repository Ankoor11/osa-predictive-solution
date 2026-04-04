"""
Pydantic v2 Response Models
============================
Defines the exact JSON shapes returned to clients.  The frontend ``api.js``
service expects these field names; any deviation here must also be updated
there.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ─── Static ────────────────────────────────────────────────────────────────────

class StaticPredictionResponse(BaseModel):
    """Response from POST /predict-static."""

    static_risk: float = Field(
        ..., ge=0.0, le=1.0, description="Raw XGBoost probability [0, 1]"
    )
    risk_score: float = Field(
        ..., ge=0.0, le=100.0, description="Risk as a 0-100 percentage for the UI"
    )
    risk_level: str = Field(
        ..., description="'high', 'moderate', or 'low'"
    )
    risk_label: str = Field(
        ..., description="Human-readable class label from the model"
    )
    model_version: str
    feature_importance: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="List of {feature, importance, direction} dicts"
    )
    explanation: str = Field(
        default="", description="Short narrative explanation of the prediction"
    )


# ─── Time-Series ───────────────────────────────────────────────────────────────

class ExtractedFeatures(BaseModel):
    """Computed aggregate features from the raw time-series data."""

    mean_hr: float
    std_hr: float
    min_hr: float
    max_hr: float
    rmssd: float
    sdnn: float
    pnn50: float
    movement_intensity: float
    movement_variance: float
    spikes_count: int
    window_count: int


class TimeSeriesPredictionResponse(BaseModel):
    """Response from POST /predict-timeseries."""

    ts_risk: float = Field(..., ge=0.0, le=1.0, description="Model probability [0, 1]")
    risk_score: float = Field(..., ge=0.0, le=100.0)
    risk_level: str
    features: ExtractedFeatures
    insights: List[str] = Field(default_factory=list)
    window_count: int
    model_version: str


# ─── Fused / Final ─────────────────────────────────────────────────────────────

class FinalPredictionResponse(BaseModel):
    """Response from POST /predict-final."""

    final_risk: float = Field(
        ..., ge=0.0, le=1.0, description="Sigmoid-fused probability [0, 1]"
    )
    risk_score: float = Field(..., ge=0.0, le=100.0)
    risk_level: str
    risk_label: str
    static_risk: float = Field(..., ge=0.0, le=1.0)
    ts_risk: float = Field(..., ge=0.0, le=1.0)
    static_contribution: float = Field(
        ..., description="Weighted contribution of the static model to final_risk"
    )
    ts_contribution: float = Field(
        ..., description="Weighted contribution of the time-series model to final_risk"
    )
    fusion_weights: Dict[str, float]
    model_version: str


# ─── Explainability ────────────────────────────────────────────────────────────

class FeatureImportanceItem(BaseModel):
    feature: str
    importance: float
    direction: str = Field(..., description="'risk' or 'protective'")


class ShapValue(BaseModel):
    feature: str
    value: Any = Field(..., description="Input feature value")
    shap: float = Field(..., description="SHAP contribution (signed)")
    direction: str


class ExplainResponse(BaseModel):
    """Response from GET /explain."""

    static_feature_importance: List[FeatureImportanceItem]
    shap_values: Optional[List[ShapValue]] = None
    ts_feature_importance: Optional[List[FeatureImportanceItem]] = None
    model_version: str
    note: str = ""


# ─── Error ─────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Structured error body returned for 4xx and 5xx responses."""

    error: str = Field(..., description="Exception class name")
    detail: str = Field(..., description="Human-readable description")
    code: int = Field(..., description="HTTP status code")

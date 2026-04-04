"""
Pydantic v2 Request Models
===========================
All inbound payloads are validated here with strict typing and rich
field-level documentation so the auto-generated OpenAPI spec doubles as
developer documentation.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ─── Static Prediction ─────────────────────────────────────────────────────────

class StaticPredictionRequest(BaseModel):
    """Structured health-profile payload for the XGBoost static risk model.

    The 11 required features match exactly what was used during training
    (see ``model_artifacts/model_metadata.json``). Extra fields are silently
    ignored so the frontend can send ``height_cm`` / ``weight_kg`` helpers
    without causing validation errors.
    """

    # Core features – names must match model_metadata.json `feature_names`
    bmi: float = Field(..., ge=10.0, le=70.0, description="Body Mass Index (kg/m²)")
    age_years: float = Field(..., ge=1, le=120, description="Age in years")
    gender: str = Field(..., description="'Male' or 'Female'")
    snoring_frequency_nights_per_week: float = Field(
        ..., ge=0, le=7, description="Nights per week the patient snores"
    )
    sleep_duration_hours: float = Field(
        ..., ge=0.0, le=24.0, description="Average nightly sleep duration"
    )
    smoking_status: str = Field(
        ..., description="One of: 'Never', 'Former', 'Current'"
    )
    smoking_intensity_cigarettes_per_day: float = Field(
        default=0.0, ge=0, description="Cigarettes per day (0 if non-smoker)"
    )
    alcohol_frequency: str = Field(
        ..., description="One of: 'Never', 'Occasionally', 'Weekly', 'Daily'"
    )
    alcohol_drinks_per_week: float = Field(
        default=0.0, ge=0, description="Standard drinks per week"
    )
    exercise_days_per_week: float = Field(
        ..., ge=0, le=7, description="Days per week of moderate exercise"
    )
    exercise_duration_minutes: float = Field(
        default=0.0, ge=0, description="Minutes per session"
    )

    # Optional helper fields (used by frontend for BMI calculation)
    height_cm: Optional[float] = Field(default=None, ge=50, le=300, exclude=True)
    weight_kg: Optional[float] = Field(default=None, ge=10, le=500, exclude=True)

    # Optional fusion weight overrides
    fusion_w1: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    fusion_w2: Optional[float] = Field(default=None, ge=0.0, le=1.0)

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, v: str) -> str:
        allowed = {"Male", "Female"}
        if v not in allowed:
            raise ValueError(f"gender must be one of {allowed}, got '{v}'")
        return v

    @field_validator("smoking_status")
    @classmethod
    def validate_smoking(cls, v: str) -> str:
        allowed = {"Never", "Former", "Current"}
        if v not in allowed:
            raise ValueError(f"smoking_status must be one of {allowed}")
        return v

    @field_validator("alcohol_frequency")
    @classmethod
    def validate_alcohol(cls, v: str) -> str:
        allowed = {"Never", "Occasionally", "Weekly", "Daily"}
        if v not in allowed:
            raise ValueError(f"alcohol_frequency must be one of {allowed}")
        return v

    model_config = {"extra": "ignore"}


# ─── Time-Series Prediction ────────────────────────────────────────────────────

class TimeSeriesFrame(BaseModel):
    """A single physiological measurement frame from the mobile/wearable device."""

    timestamp: Optional[str] = Field(
        default=None, description="ISO-8601 timestamp (UTC preferred)"
    )
    heart_rate: float = Field(..., ge=20.0, le=300.0, description="Heart rate in bpm")
    rr_interval: float = Field(
        ..., ge=100.0, le=3000.0, description="RR interval in milliseconds"
    )
    accel_x: float = Field(..., description="Accelerometer X-axis (m/s²)")
    accel_y: float = Field(..., description="Accelerometer Y-axis (m/s²)")
    accel_z: float = Field(..., description="Accelerometer Z-axis (m/s²)")


class TimeSeriesPredictionRequest(BaseModel):
    """JSON body for the time-series endpoint (alternative to CSV upload)."""

    data: List[TimeSeriesFrame] = Field(
        ..., min_length=10, description="Ordered list of sensor frames"
    )

    @model_validator(mode="after")
    def check_minimum_length(self) -> "TimeSeriesPredictionRequest":
        if len(self.data) < 10:
            raise ValueError("At least 10 frames are required for analysis")
        return self


# ─── Final Fused Prediction ────────────────────────────────────────────────────

class FinalPredictionRequest(BaseModel):
    """Combined payload for the full fusion pipeline.

    Embeds both the static health profile and the time-series frames in one
    request so the gateway / mobile app only needs a single API call.
    """

    # Static portion (same fields as StaticPredictionRequest but flat)
    bmi: float = Field(..., ge=10.0, le=70.0)
    age_years: float = Field(..., ge=1, le=120)
    gender: str = Field(...)
    snoring_frequency_nights_per_week: float = Field(..., ge=0, le=7)
    sleep_duration_hours: float = Field(..., ge=0.0, le=24.0)
    smoking_status: str = Field(...)
    smoking_intensity_cigarettes_per_day: float = Field(default=0.0, ge=0)
    alcohol_frequency: str = Field(...)
    alcohol_drinks_per_week: float = Field(default=0.0, ge=0)
    exercise_days_per_week: float = Field(..., ge=0, le=7)
    exercise_duration_minutes: float = Field(default=0.0, ge=0)

    # Time-series portion
    timeseries: List[TimeSeriesFrame] = Field(
        ..., min_length=10, description="Ordered list of sensor frames"
    )

    # Optional fusion weight overrides
    fusion_w1: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    fusion_w2: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    fusion_bias: Optional[float] = Field(default=None)

    model_config = {"extra": "ignore"}

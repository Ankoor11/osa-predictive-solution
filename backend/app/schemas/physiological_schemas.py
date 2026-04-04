"""
Pydantic v2 Schemas for Physiological Data (HRV + Actinography)
================================================================
Used by both the REST and WebSocket endpoints.
All field names match the CSV export schema for 1:1 traceability.
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ─── Sensor Input Models ────────────────────────────────────────────────────────

class PPGSensorData(BaseModel):
    """Single PPG (flash-light / photoplethysmography) sensor sample."""
    sensor_type: str = "PPG"
    sensor_id: str = "flash_light_001"
    timestamp_ms: float = Field(..., description="Milliseconds since Unix epoch")
    intensity: float = Field(..., ge=0, description="Raw ADC light intensity value")
    intensity_bits: int = Field(default=12, ge=8, le=16, description="ADC bit depth")
    sampling_frequency_hz: float = Field(default=100.0, gt=0)
    unit: str = "raw_adc"


class AccelerometerData(BaseModel):
    """Single 3-axis accelerometer sample."""
    sensor_type: str = "ACCELEROMETER"
    sensor_id: str = "imu_001"
    timestamp_ms: float = Field(..., description="Milliseconds since Unix epoch")
    acceleration_x_g: float = Field(..., description="X-axis acceleration (g)")
    acceleration_y_g: float = Field(..., description="Y-axis acceleration (g)")
    acceleration_z_g: float = Field(..., description="Z-axis acceleration (g)")
    sampling_frequency_hz: float = Field(default=50.0, gt=0)
    unit: str = "g"


# ─── Batch Processing Request ───────────────────────────────────────────────────

class BatchPPGData(BaseModel):
    """Simplified PPG data point for batch requests."""
    timestamp_ms: float
    intensity: float = Field(..., ge=0)


class BatchAccelData(BaseModel):
    """Simplified accelerometer data point for batch requests."""
    timestamp_ms: float
    x: float
    y: float
    z: float


class PhysiologicalBatchRequest(BaseModel):
    """Full batch request containing PPG and/or accelerometer data streams."""
    session_id: str = Field(default="default_session", description="Unique session identifier")
    ppg_data: Optional[List[BatchPPGData]] = Field(
        default=None, description="PPG intensity samples"
    )
    accelerometer_data: Optional[List[BatchAccelData]] = Field(
        default=None, description="3-axis accelerometer samples"
    )
    sampling_frequencies: Optional[dict] = Field(
        default=None,
        description='{"ppg_hz": 100, "accel_hz": 50}'
    )

    model_config = {"extra": "ignore"}


# ─── HRV Metrics Response ───────────────────────────────────────────────────────

class HRVQuality(BaseModel):
    signal_quality_score: float = Field(..., ge=0.0, le=1.0)
    data_validity: str
    rr_intervals_detected: int
    outliers_removed: int = 0
    notes: str = ""


class HRVMetrics(BaseModel):
    heart_rate_mean: float
    heart_rate_std: float
    rr_interval_mean: float
    rr_interval_std: float
    sdnn: float
    rmssd: float
    pnn50: float
    vlf_power: float
    lf_power: float
    hf_power: float
    lf_hf_ratio: float
    total_power: float
    sample_entropy: float
    dfa_alpha1: float
    dfa_alpha2: float


class HRVWindowResponse(BaseModel):
    session_id: str
    window_timestamp: str
    window_id: int
    metrics: HRVMetrics
    quality: HRVQuality


# ─── Actinography Metrics Response ──────────────────────────────────────────────

class ActinographyQuality(BaseModel):
    signal_quality_score: float = Field(..., ge=0.0, le=1.0)
    data_validity: str
    data_dropouts: int = 0
    notes: str = ""


class ActinographyMetrics(BaseModel):
    total_activity_count: float
    mean_acceleration_g: float
    peak_acceleration_g: float
    acceleration_variability: float
    movement_duration_sec: float
    movement_duration_percent: float
    activity_level: str
    rest_period_duration: float
    activity_bouts: float
    fragmentation_index: float
    x_dominance: float
    y_dominance: float
    z_dominance: float
    immobility_index: float
    movement_arousal_count: float
    jerk_index: float
    postural_change_frequency: float


class ActinographyWindowResponse(BaseModel):
    session_id: str
    window_timestamp: str
    window_id: int
    metrics: ActinographyMetrics
    quality: ActinographyQuality


# ─── Combined Response ──────────────────────────────────────────────────────────

class CombinedPhysiologicalData(BaseModel):
    """Merged HRV + Actinography feature row for model input."""
    timestamp_iso8601: str
    heart_rate: float
    sdnn: float
    rmssd: float
    pnn50: float
    lf_hf_ratio: float
    total_activity_count: float
    mean_acceleration: float
    activity_level: str
    immobility_index: float
    dfa_alpha1: float
    sample_entropy: float
    postural_change_frequency: float
    combined_quality_score: float


# ─── Quality Report ─────────────────────────────────────────────────────────────

class QualityReport(BaseModel):
    session_id: str
    hrv_windows_valid: int
    hrv_windows_total: int
    actin_windows_valid: int
    actin_windows_total: int
    mean_hrv_quality: float
    mean_actin_quality: float
    overall_quality: float
    recommendations: List[str] = []


# ─── CSV Export Request ─────────────────────────────────────────────────────────

class CSVExportRequest(BaseModel):
    session_id: str
    export_type: Literal["hrv", "actinography", "combined"] = "combined"
    filename: Optional[str] = None

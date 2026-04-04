"""
IPPG Pydantic v2 Schemas
==========================
Request and response models for the IPPG heart-rate processing endpoints.
All field names match the processor output for 1:1 traceability.
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ─── Request Models ─────────────────────────────────────────────────────────


class IPPGFrameInput(BaseModel):
    """A single camera frame sample for the IPPG pipeline."""

    timestamp: float = Field(
        ..., description="Frame timestamp (seconds since session start, or epoch ms)"
    )
    green_intensity: float = Field(
        ..., ge=0, description="Mean green-channel intensity of the ROI"
    )


class IPPGBufferRequest(BaseModel):
    """Batch request containing a full signal buffer for processing."""

    session_id: str = Field(
        default="default_session", description="Unique session identifier"
    )
    fps: float = Field(
        default=30.0, gt=0, description="Approximate camera frame rate (Hz)"
    )
    frames: List[IPPGFrameInput] = Field(
        ..., min_length=1, description="Ordered list of frame samples"
    )

    model_config = {"extra": "ignore"}


class IPPGStreamFrameRequest(BaseModel):
    """Single-frame push request for real-time streaming mode."""

    session_id: str = Field(
        default="default_session", description="Unique session identifier"
    )
    fps: float = Field(default=30.0, gt=0)
    timestamp: float = Field(..., description="Frame timestamp")
    green_intensity: float = Field(..., ge=0, description="Mean green-channel intensity")

    model_config = {"extra": "ignore"}


# ─── Response Models ────────────────────────────────────────────────────────


class IPPGHRVMetrics(BaseModel):
    """Time-domain HRV features extracted from RR intervals."""

    rmssd: float = Field(default=0.0, description="Root Mean Square of Successive Differences (ms)")
    sdnn: float = Field(default=0.0, description="Standard Deviation of NN Intervals (ms)")
    pnn50: float = Field(default=0.0, description="Percentage of RR diffs > 50 ms (%)")
    mean_rr: float = Field(default=0.0, description="Mean RR interval (ms)")
    rr_count: int = Field(default=0, description="Number of valid RR intervals")


class IPPGBPMPoint(BaseModel):
    """Single point in the rolling BPM time series."""

    timestamp: float
    bpm: float


class IPPGTimeSeries(BaseModel):
    """Time-series data returned by the IPPG processor."""

    timestamps: List[float] = Field(default_factory=list)
    raw_signal: List[float] = Field(default_factory=list)
    filtered_signal: List[float] = Field(default_factory=list)
    peaks: List[int] = Field(default_factory=list)
    bpm_series: List[IPPGBPMPoint] = Field(default_factory=list)
    rr_intervals_ms: List[float] = Field(default_factory=list)


class IPPGProcessingResult(BaseModel):
    """Full IPPG processing result matching the canonical output format."""

    status: Literal[
        "valid", "NO_FINGER", "INVALID_SIGNAL", "UNRELIABLE"
    ] = Field(..., description="Processing status flag")
    bpm: float = Field(default=0, description="Computed heart rate (beats per minute)")
    confidence: float = Field(
        default=0.0, ge=0, le=1, description="Composite confidence score"
    )
    signal_quality: float = Field(
        default=0.0, ge=0, le=1, description="Signal Quality Index"
    )
    fft_bpm: float = Field(
        default=0.0, description="FFT-derived BPM for cross-validation"
    )
    artifact_ratio: float = Field(
        default=0.0, ge=0, le=1,
        description="Fraction of frames flagged as motion artefacts",
    )
    hrv: IPPGHRVMetrics = Field(default_factory=IPPGHRVMetrics)
    time_series: IPPGTimeSeries = Field(default_factory=IPPGTimeSeries)


class IPPGBufferResponse(BaseModel):
    """Wrapper response for the buffer processing endpoint."""

    session_id: str
    result: IPPGProcessingResult


class IPPGStreamResponse(BaseModel):
    """Response for single-frame streaming mode.

    Includes ``ready`` flag indicating whether the buffer has accumulated
    enough data for a full processing pass.
    """

    session_id: str
    buffer_duration_sec: float = Field(
        ..., description="Current buffer duration (seconds)"
    )
    buffer_samples: int = Field(..., description="Current sample count")
    ready: bool = Field(
        ..., description="True when buffer has ≥ 8 s of data for processing"
    )
    result: Optional[IPPGProcessingResult] = Field(
        default=None,
        description="Processing result (populated only when ready=True)",
    )

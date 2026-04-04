"""
IPPG Processing Routes
========================
REST endpoints for camera-based heart-rate extraction.

Endpoints
---------
POST /api/v1/ippg/process-buffer   – process a full signal buffer (batch)
POST /api/v1/ippg/push-frame       – push a single frame (real-time streaming)
POST /api/v1/ippg/reset             – clear session buffer
GET  /api/v1/ippg/status/{session}  – current buffer status
"""

from __future__ import annotations

import logging
from typing import Dict

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse

from app.schemas.ippg_schemas import (
    IPPGBufferRequest,
    IPPGBufferResponse,
    IPPGProcessingResult,
    IPPGStreamFrameRequest,
    IPPGStreamResponse,
)
from app.services.ippg_processor import (
    DEFAULT_BUFFER_DURATION_SEC,
    IPPGProcessor,
    IPPGSignalBuffer,
    MAX_BUFFER_DURATION_SEC,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/ippg", tags=["IPPG"])

# In-memory session buffers (per-session, not persisted across restarts)
_buffers: Dict[str, IPPGSignalBuffer] = {}


def _get_or_create_buffer(session_id: str) -> IPPGSignalBuffer:
    if session_id not in _buffers:
        _buffers[session_id] = IPPGSignalBuffer(
            max_duration_sec=MAX_BUFFER_DURATION_SEC
        )
    return _buffers[session_id]


# ─── Batch / Buffer Processing ─────────────────────────────────────────────


@router.post(
    "/process-buffer",
    response_model=IPPGBufferResponse,
    summary="Process a complete IPPG signal buffer",
    description=(
        "Accepts an ordered array of (timestamp, green_intensity) frame samples "
        "and executes the full 10-stage pipeline: finger validation → motion "
        "artefact detection → bandpass filtering → SQI → peak detection → "
        "BPM → FFT cross-validation → rolling BPM → HRV extraction."
    ),
)
async def process_buffer(body: IPPGBufferRequest) -> IPPGBufferResponse:
    """Process a full buffer of IPPG frame data and return structured results."""
    import numpy as np

    timestamps = np.array([f.timestamp for f in body.frames], dtype=np.float64)
    intensities = np.array([f.green_intensity for f in body.frames], dtype=np.float64)

    try:
        result_dict = IPPGProcessor.process_buffer(timestamps, intensities, fs=body.fps)
    except Exception as exc:
        logger.exception("IPPG buffer processing failed for session %s", body.session_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Processing error: {exc}",
        ) from exc

    return IPPGBufferResponse(
        session_id=body.session_id,
        result=IPPGProcessingResult(**result_dict),
    )


# ─── Single-Frame Streaming ────────────────────────────────────────────────


@router.post(
    "/push-frame",
    response_model=IPPGStreamResponse,
    summary="Push a single camera frame (real-time mode)",
    description=(
        "Appends a single frame to the session's sliding window buffer. "
        "When the buffer reaches ≥ 8 seconds of data the full pipeline is "
        "executed automatically. Ideal for frame-by-frame streaming from a "
        "mobile camera."
    ),
)
async def push_frame(body: IPPGStreamFrameRequest) -> IPPGStreamResponse:
    """Push one frame into the sliding window and optionally process."""
    buf = _get_or_create_buffer(body.session_id)
    buf.push(body.timestamp, body.green_intensity)

    duration = buf.duration_sec
    ready = duration >= DEFAULT_BUFFER_DURATION_SEC

    result = None
    if ready:
        import numpy as np
        timestamps, raw_signal = buf.snapshot()
        try:
            result_dict = IPPGProcessor.process_buffer(timestamps, raw_signal, fs=body.fps)
            result = IPPGProcessingResult(**result_dict)
        except Exception as exc:
            logger.exception("IPPG streaming processing failed for session %s", body.session_id)
            # Don't fail the push — just skip the result
            result = None

    return IPPGStreamResponse(
        session_id=body.session_id,
        buffer_duration_sec=round(duration, 2),
        buffer_samples=buf.length,
        ready=ready,
        result=result,
    )


# ─── Session Management ────────────────────────────────────────────────────


@router.post(
    "/reset",
    summary="Clear the session's signal buffer",
)
async def reset_buffer(session_id: str = "default_session") -> JSONResponse:
    """Clear all data in the session buffer to start fresh."""
    if session_id in _buffers:
        _buffers[session_id].clear()
        return JSONResponse(content={"session_id": session_id, "status": "cleared"})
    return JSONResponse(content={"session_id": session_id, "status": "not_found"})


@router.get(
    "/status/{session_id}",
    summary="Get current buffer status",
)
async def buffer_status(session_id: str) -> JSONResponse:
    """Return the current state of a session's signal buffer."""
    buf = _buffers.get(session_id)
    if buf is None:
        return JSONResponse(content={
            "session_id": session_id,
            "exists": False,
            "buffer_duration_sec": 0.0,
            "buffer_samples": 0,
        })
    return JSONResponse(content={
        "session_id": session_id,
        "exists": True,
        "buffer_duration_sec": round(buf.duration_sec, 2),
        "buffer_samples": buf.length,
    })

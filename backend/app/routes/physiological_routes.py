"""
Physiological Data Routes (HRV + Actinography)
================================================
REST endpoints for batch processing and CSV export.
WebSocket endpoints for real-time streaming are in physiological_ws.py.

Endpoints
---------
POST /api/v1/hrv/process-batch          – process PPG data, return HRV windows
POST /api/v1/actinography/process-batch – process accel data, return windows
POST /api/v1/physiological/process-batch – process both streams
GET  /api/v1/hrv/metrics/{session_id}   – get cached HRV results
GET  /api/v1/actinography/metrics/{session_id} – get cached actinography results
POST /api/v1/export/csv                 – export to CSV file, return path
GET  /api/v1/quality-report/{session_id} – quality summary
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse

from app.schemas.physiological_schemas import (
    ActinographyWindowResponse,
    CSVExportRequest,
    HRVWindowResponse,
    PhysiologicalBatchRequest,
    QualityReport,
)
from app.services.hrv_processor import HRVProcessor
from app.services.actinography_processor import ActinographyProcessor
from app.services.sensor_data_manager import SensorDataManager
from app.utils.csv_exporter import CSVExporter, HRV_COLUMNS, ACTINOGRAPHY_COLUMNS, COMBINED_COLUMNS
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1")

# In-memory session registry (no persistence – stateless per restart)
_sessions: Dict[str, SensorDataManager] = {}


def _get_or_create_session(session_id: str) -> SensorDataManager:
    if session_id not in _sessions:
        _sessions[session_id] = SensorDataManager(
            session_id=session_id,
            ppg_fs=settings.hrv_ppg_sampling_hz,
            accel_fs=settings.actin_accel_sampling_hz,
            export_dir=settings.csv_export_dir,
        )
    return _sessions[session_id]


# ─── HRV Batch Processing ──────────────────────────────────────────────────────

@router.post(
    "/hrv/process-batch",
    summary="Process PPG batch → HRV metrics",
    tags=["HRV"],
)
async def hrv_process_batch(body: PhysiologicalBatchRequest) -> JSONResponse:
    """Accept a batch of PPG samples, extract HRV features, return metric windows."""
    if not body.ppg_data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="'ppg_data' array is required for HRV processing.",
        )

    session = _get_or_create_session(body.session_id)
    session.register_ppg_batch(
        [d.timestamp_ms for d in body.ppg_data],
        [d.intensity for d in body.ppg_data],
    )

    try:
        rows = session.process_hrv()
    except Exception as exc:
        logger.exception("HRV processing error for session %s", body.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={
        "session_id": body.session_id,
        "windows_processed": len(rows),
        "data": rows,
    })


# ─── Actinography Batch Processing ─────────────────────────────────────────────

@router.post(
    "/actinography/process-batch",
    summary="Process accelerometer batch → Actinography metrics",
    tags=["Actinography"],
)
async def actinography_process_batch(body: PhysiologicalBatchRequest) -> JSONResponse:
    """Accept a batch of accelerometer samples, compute actinography features."""
    if not body.accelerometer_data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="'accelerometer_data' array is required for actinography processing.",
        )

    session = _get_or_create_session(body.session_id)
    session.register_accel_batch(
        [d.timestamp_ms for d in body.accelerometer_data],
        [d.x for d in body.accelerometer_data],
        [d.y for d in body.accelerometer_data],
        [d.z for d in body.accelerometer_data],
    )

    try:
        rows = session.process_actinography()
    except Exception as exc:
        logger.exception("Actinography processing error for session %s", body.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={
        "session_id": body.session_id,
        "windows_processed": len(rows),
        "data": rows,
    })


# ─── Combined Batch Processing ─────────────────────────────────────────────────

@router.post(
    "/physiological/process-batch",
    summary="Process both PPG and accelerometer batches",
    tags=["HRV", "Actinography"],
)
async def physiological_process_batch(body: PhysiologicalBatchRequest) -> JSONResponse:
    """Process PPG + accelerometer data and return merged feature rows."""
    session = _get_or_create_session(body.session_id)

    if body.ppg_data:
        session.register_ppg_batch(
            [d.timestamp_ms for d in body.ppg_data],
            [d.intensity for d in body.ppg_data],
        )
    if body.accelerometer_data:
        session.register_accel_batch(
            [d.timestamp_ms for d in body.accelerometer_data],
            [d.x for d in body.accelerometer_data],
            [d.y for d in body.accelerometer_data],
            [d.z for d in body.accelerometer_data],
        )

    try:
        results = session.process_all()
        combined = session.synchronize_streams()
    except Exception as exc:
        logger.exception("Combined processing error for session %s", body.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={
        "session_id": body.session_id,
        "hrv_windows": len(results["hrv"]),
        "actinography_windows": len(results["actinography"]),
        "combined_rows": len(combined),
        "hrv_data": results["hrv"],
        "actinography_data": results["actinography"],
        "combined_data": combined,
    })


# ─── GET Metrics ───────────────────────────────────────────────────────────────

@router.get(
    "/hrv/metrics/{session_id}",
    summary="Retrieve cached HRV windows for a session",
    tags=["HRV"],
)
async def get_hrv_metrics(session_id: str) -> JSONResponse:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    return JSONResponse(content={
        "session_id": session_id,
        "data": session.get_hrv_results(),
    })


@router.get(
    "/actinography/metrics/{session_id}",
    summary="Retrieve cached Actinography windows for a session",
    tags=["Actinography"],
)
async def get_actinography_metrics(session_id: str) -> JSONResponse:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    return JSONResponse(content={
        "session_id": session_id,
        "data": session.get_actin_results(),
    })


# ─── CSV Export ────────────────────────────────────────────────────────────────

@router.post(
    "/export/csv",
    summary="Export session data to CSV",
    tags=["Export"],
)
async def export_csv(body: CSVExportRequest) -> JSONResponse:
    """Trigger CSV export for a session.  Returns file path on success."""
    session = _sessions.get(body.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{body.session_id}' not found.")

    try:
        path = session.export_to_csv(
            export_type=body.export_type,
            filename=body.filename,
        )
    except Exception as exc:
        logger.exception("CSV export failed for session %s", body.session_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return JSONResponse(content={
        "session_id": body.session_id,
        "export_type": body.export_type,
        "file_path": path,
        "status": "success",
    })


@router.get(
    "/export/csv/download/{session_id}",
    summary="Download combined CSV for a session",
    tags=["Export"],
)
async def download_csv(session_id: str) -> StreamingResponse:
    """Stream the combined CSV directly as a download response."""
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    combined = session.synchronize_streams()
    exporter = CSVExporter()
    csv_bytes = exporter.to_csv_bytes(combined, COMBINED_COLUMNS)

    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="combined_{session_id}.csv"'
        },
    )


# ─── Quality Report ────────────────────────────────────────────────────────────

@router.get(
    "/quality-report/{session_id}",
    summary="Signal quality summary for a session",
    tags=["Quality"],
)
async def quality_report(session_id: str) -> JSONResponse:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
    report = session.validate_data_quality()
    return JSONResponse(content=report)

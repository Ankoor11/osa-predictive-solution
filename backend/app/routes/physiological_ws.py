"""
WebSocket Endpoints for Real-Time Physiological Streaming
===========================================================
Three WebSocket paths:

  /ws/hrv-stream      – accepts PPG frames one-by-one, replies with HRV update
                        every time a complete analysis window is available.
  /ws/actin-stream    – accepts accelerometer frames, replies with actinography
                        window metrics when a window fills up.
  /ws/combined-stream – accepts both frame types (discriminated by 'sensor_type'),
                        replies with a combined update once both streams have data.
"""

from __future__ import annotations

import json
import logging
from typing import Dict, Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.sensor_data_manager import SensorDataManager
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["WebSocket – Physiological"])

# Session cache shared with REST routes
_ws_sessions: Dict[str, SensorDataManager] = {}


def _get_or_create(session_id: str) -> SensorDataManager:
    if session_id not in _ws_sessions:
        _ws_sessions[session_id] = SensorDataManager(
            session_id=session_id,
            ppg_fs=settings.hrv_ppg_sampling_hz,
            accel_fs=settings.actin_accel_sampling_hz,
            export_dir=settings.csv_export_dir,
        )
    return _ws_sessions[session_id]


# ─── HRV Stream ─────────────────────────────────────────────────────────────────

@router.websocket("/ws/hrv-stream")
async def hrv_stream(ws: WebSocket) -> None:
    """Real-time PPG streaming endpoint.

    Client sends JSON frames:
    ``{ "session_id": "...", "timestamp_ms": 1234567890, "intensity": 2847 }``

    Server replies with HRV window metrics once sufficient data accumulates
    (every ``settings.hrv_window_size_sec`` seconds at 50% overlap).
    """
    await ws.accept()
    session_id = ws.query_params.get("session_id", "hrv_default")
    session = _get_or_create(session_id)

    logger.info("[WS/hrv-stream] Client connected – session: %s", session_id)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_json({"error": "Invalid JSON"})
                continue

            ts = float(data.get("timestamp_ms", 0))
            intensity = float(data.get("intensity", 0))
            session.push_ppg_sample(ts, intensity)

            # Process and send window if we have enough data
            window_samples = int(settings.hrv_ppg_sampling_hz * settings.hrv_window_size_sec)
            if len(session._ppg_t) >= window_samples:
                rows = session.process_hrv()
                if rows:
                    await ws.send_json({
                        "type": "hrv_window",
                        "session_id": session_id,
                        "latest": rows[-1],
                    })

    except WebSocketDisconnect:
        logger.info("[WS/hrv-stream] Client disconnected – session: %s", session_id)


# ─── Actinography Stream ─────────────────────────────────────────────────────────

@router.websocket("/ws/actin-stream")
async def actin_stream(ws: WebSocket) -> None:
    """Real-time accelerometer streaming endpoint.

    Client sends JSON frames:
    ``{ "session_id": "...", "timestamp_ms": 1234567890,
        "acceleration_x_g": 0.02, "acceleration_y_g": -0.01, "acceleration_z_g": 0.99 }``
    """
    await ws.accept()
    session_id = ws.query_params.get("session_id", "actin_default")
    session = _get_or_create(session_id)

    logger.info("[WS/actin-stream] Client connected – session: %s", session_id)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_json({"error": "Invalid JSON"})
                continue

            ts = float(data.get("timestamp_ms", 0))
            ax = float(data.get("acceleration_x_g", 0))
            ay = float(data.get("acceleration_y_g", 0))
            az = float(data.get("acceleration_z_g", 0))
            session.push_accel_sample(ts, ax, ay, az)

            window_samples = int(settings.actin_accel_sampling_hz * settings.actin_window_size_sec)
            if len(session._accel_t) >= window_samples:
                rows = session.process_actinography()
                if rows:
                    await ws.send_json({
                        "type": "actinography_window",
                        "session_id": session_id,
                        "latest": rows[-1],
                    })

    except WebSocketDisconnect:
        logger.info("[WS/actin-stream] Client disconnected – session: %s", session_id)


# ─── Combined Stream ─────────────────────────────────────────────────────────────

@router.websocket("/ws/combined-stream")
async def combined_stream(ws: WebSocket) -> None:
    """Unified real-time stream accepting both PPG and accelerometer frames.

    Discriminated by the ``sensor_type`` field:
    - ``"PPG"``             → routed to HRV processor
    - ``"ACCELEROMETER"``   → routed to Actinography processor

    Replies with a combined update once both streams have produced windows.
    """
    await ws.accept()
    session_id = ws.query_params.get("session_id", "combined_default")
    session = _get_or_create(session_id)

    logger.info("[WS/combined-stream] Client connected – session: %s", session_id)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_json({"error": "Invalid JSON"})
                continue

            sensor_type = str(data.get("sensor_type", "")).upper()
            ts = float(data.get("timestamp_ms", 0))

            if sensor_type == "PPG":
                session.push_ppg_sample(ts, float(data.get("intensity", 0)))
            elif sensor_type == "ACCELEROMETER":
                session.push_accel_sample(
                    ts,
                    float(data.get("acceleration_x_g", 0)),
                    float(data.get("acceleration_y_g", 0)),
                    float(data.get("acceleration_z_g", 0)),
                )
            else:
                await ws.send_json({"warning": f"Unknown sensor_type: {sensor_type}"})
                continue

            # Trigger combined processing once both buffers are ready
            ppg_ready = len(session._ppg_t) >= int(settings.hrv_ppg_sampling_hz * settings.hrv_window_size_sec)
            accel_ready = len(session._accel_t) >= int(settings.actin_accel_sampling_hz * settings.actin_window_size_sec)

            if ppg_ready and accel_ready:
                results = session.process_all()
                combined = session.synchronize_streams()
                if combined:
                    await ws.send_json({
                        "type": "combined_update",
                        "session_id": session_id,
                        "hrv_windows": len(results["hrv"]),
                        "actin_windows": len(results["actinography"]),
                        "latest_combined": combined[-1] if combined else {},
                    })

    except WebSocketDisconnect:
        logger.info("[WS/combined-stream] Client disconnected – session: %s", session_id)

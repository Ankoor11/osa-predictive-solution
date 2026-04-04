"""
Time-Series Prediction Routes + WebSocket Stream
==================================================
Endpoints
---------
POST /predict-timeseries
    Accept either a JSON body ``{ "data": [...] }`` or a multipart CSV upload.
    Returns extracted features + TS model risk.

WebSocket /ws/stream
    Streaming endpoint for real-time wearable data.  Accepts JSON frames,
    maintains a configurable sliding window, and pushes risk updates every
    ``WS_PUSH_INTERVAL`` new frames.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from typing import Any, Deque, Dict, List

from fastapi import (
    APIRouter,
    File,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.schemas.request_models import TimeSeriesPredictionRequest
from app.schemas.response_models import ErrorResponse, TimeSeriesPredictionResponse
from app.services.prediction_service import run_ts_prediction
from app.utils.csv_parser import parse_csv_bytes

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


# ─── POST /predict-timeseries ─────────────────────────────────────────────────

@router.post(
    "/predict-timeseries",
    response_model=TimeSeriesPredictionResponse,
    summary="Time-series OSA risk prediction",
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def predict_timeseries(request: Request) -> TimeSeriesPredictionResponse:
    """Accept either a **multipart/form-data CSV upload** or a **JSON body**.

    JSON body format::

        {
            "data": [
                {
                    "timestamp": "2024-01-01T23:00:00Z",
                    "heart_rate": 68,
                    "rr_interval": 882,
                    "accel_x": 0.02,
                    "accel_y": -0.01,
                    "accel_z": 9.79
                },
                ...
            ]
        }

    CSV format: one row per frame with columns
    ``timestamp, heart_rate, rr_interval, accel_x, accel_y, accel_z``.
    """
    content_type: str = request.headers.get("content-type", "")

    # ── Branch 1: multipart/form-data CSV ─────────────────────────────────
    if "multipart/form-data" in content_type:
        form = await request.form()
        file_field = form.get("file")
        if file_field is None or not hasattr(file_field, "read"):
            return _structured_error(
                ValueError("Multipart form must include a 'file' field"),
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        raw_bytes = await file_field.read()
        frames, errors = parse_csv_bytes(raw_bytes)
        if errors:
            return _structured_error(
                ValueError("; ".join(errors)),
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    # ── Branch 2: application/json ────────────────────────────────────────
    elif "application/json" in content_type:
        try:
            body_bytes = await request.body()
            payload = json.loads(body_bytes)
            req = TimeSeriesPredictionRequest.model_validate(payload)
            frames = [f.model_dump() for f in req.data]
        except Exception as exc:
            return _structured_error(exc, status.HTTP_422_UNPROCESSABLE_ENTITY)

    else:
        return _structured_error(
            ValueError(
                "Unsupported Content-Type.  Use 'application/json' or "
                "'multipart/form-data' with a CSV file."
            ),
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    # ── Inference ─────────────────────────────────────────────────────────
    try:
        return run_ts_prediction(frames)
    except ValueError as exc:
        return _structured_error(exc, status.HTTP_422_UNPROCESSABLE_ENTITY)
    except RuntimeError as exc:
        return _structured_error(exc, status.HTTP_503_SERVICE_UNAVAILABLE)
    except Exception as exc:
        logger.exception("Unexpected error in predict_timeseries")
        return _structured_error(exc, status.HTTP_500_INTERNAL_SERVER_ERROR)


# ─── WebSocket /ws/stream ─────────────────────────────────────────────────────

@router.websocket("/ws/stream")
async def ws_stream(websocket: WebSocket) -> None:
    """Real-time streaming endpoint.

    Protocol
    --------
    Client → Server (JSON frame)::

        {
            "heart_rate": 72,
            "rr_interval": 833,
            "accel_x": 0.01,
            "accel_y": -0.02,
            "accel_z": 9.80
        }

    Server → Client (risk update, pushed every ``WS_PUSH_INTERVAL`` frames)::

        {
            "ts_risk": 0.42,
            "risk_score": 42.0,
            "risk_level": "moderate",
            "window_size": 60,
            "frame_count": 120
        }

    Server → Client (error)::

        { "error": "...", "detail": "...", "code": 400 }

    The connection is gracefully closed on ``WebSocketDisconnect``.
    """
    await websocket.accept()
    logger.info("WebSocket client connected: %s", websocket.client)

    window: Deque[Dict[str, Any]] = deque(maxlen=settings.ws_window_size)
    frame_count: int = 0
    push_interval: int = settings.ws_push_interval

    try:
        while True:
            try:
                raw_text = await asyncio.wait_for(websocket.receive_text(), timeout=60.0)
            except asyncio.TimeoutError:
                await websocket.send_json({"ping": "keepalive"})
                continue

            # ── Parse incoming frame ──────────────────────────────────────
            try:
                frame: Dict[str, Any] = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                await websocket.send_json(
                    {"error": "JSONDecodeError", "detail": str(exc), "code": 400}
                )
                continue

            # Validate required fields
            required = {"heart_rate", "rr_interval", "accel_x", "accel_y", "accel_z"}
            missing = required - frame.keys()
            if missing:
                await websocket.send_json(
                    {
                        "error": "MissingFields",
                        "detail": f"Missing: {sorted(missing)}",
                        "code": 400,
                    }
                )
                continue

            window.append(frame)
            frame_count += 1

            # ── Push risk update every N frames ──────────────────────────
            if frame_count % push_interval == 0 and len(window) >= 10:
                try:
                    result = run_ts_prediction(list(window))
                    await websocket.send_json(
                        {
                            "ts_risk": result.ts_risk,
                            "risk_score": result.risk_score,
                            "risk_level": result.risk_level,
                            "features": result.features.model_dump(),
                            "window_size": len(window),
                            "frame_count": frame_count,
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("WS inference error: %s", exc)
                    await websocket.send_json(
                        {"error": type(exc).__name__, "detail": str(exc), "code": 500}
                    )

    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected after %d frames", frame_count)
    except Exception as exc:
        logger.exception("Unhandled WebSocket error")
        try:
            await websocket.send_json(
                {"error": type(exc).__name__, "detail": str(exc), "code": 500}
            )
        except Exception:
            pass
    finally:
        logger.info("WebSocket session ended")

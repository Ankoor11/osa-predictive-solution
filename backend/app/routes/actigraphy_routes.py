"""
FastAPI routes for real-time actigraphy analysis.
Provides REST + WebSocket endpoints for motion detection, video analysis,
feature extraction, and integration with the OSA prediction pipeline.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import tempfile
from datetime import datetime
from typing import Dict, List

import cv2
import numpy as np
from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse
import io
import csv

from actigraphy_integration import ActigraphyAnalyzer, ActigraphyMetrics

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/actigraphy", tags=["Actigraphy"])

# Global analyser shared across REST calls
analyzer = ActigraphyAnalyzer(sampling_rate=30, window_size=60)


# ── WebSocket connection manager ────────────────────────────────────────────────
class _ConnectionManager:
    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, msg: dict) -> None:
        for conn in self.active:
            try:
                await conn.send_json(msg)
            except Exception as exc:
                logger.warning("broadcast error: %s", exc)


_mgr = _ConnectionManager()


# ═══════════════════════════════════════════════════════════════════════════════
#  REST Endpoints
# ═══════════════════════════════════════════════════════════════════════════════

@router.post("/analyze-image")
async def analyze_image(file: UploadFile = File(...)) -> JSONResponse:
    """Analyse a single uploaded image/frame for motion."""
    try:
        contents = await file.read()
        nparr = np.frombuffer(contents, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(400, "Invalid image file")

        metrics = analyzer.process_frame(frame)
        return JSONResponse({
            "status": "success",
            "timestamp": metrics.timestamp.isoformat(),
            "metrics": _metrics_dict(metrics),
        })
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("analyze-image error")
        raise HTTPException(500, str(exc))


@router.post("/analyze-video")
async def analyze_video(
    file: UploadFile = File(...),
    window_size: int = 60,
) -> JSONResponse:
    """Process an entire video file and return aggregated statistics."""
    tmp_path = None
    try:
        # Write to a temp file so cv2 can read it
        suffix = os.path.splitext(file.filename or "vid.mp4")[1]
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(await file.read())
            tmp_path = tmp.name

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(400, "Cannot open video file")

        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        vid_analyzer = ActigraphyAnalyzer(sampling_rate=int(fps), window_size=window_size)
        processed = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame = cv2.resize(frame, (640, 480))
            vid_analyzer.process_frame(frame)
            processed += 1

        cap.release()

        return JSONResponse({
            "status": "success",
            "video_info": {
                "fps": fps,
                "total_frames": frame_count,
                "duration_seconds": round(frame_count / fps, 2),
            },
            "statistics": vid_analyzer.get_window_statistics(),
            "frames_analyzed": processed,
        })
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("analyze-video error")
        raise HTTPException(500, str(exc))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.get("/window-statistics")
async def get_window_statistics() -> JSONResponse:
    """Return aggregated stats over the current analysis window."""
    return JSONResponse({"status": "success", "statistics": analyzer.get_window_statistics()})


@router.post("/reset-analyzer")
async def reset_analyzer() -> JSONResponse:
    """Clear history and start a fresh analysis session."""
    analyzer.reset()
    return JSONResponse({"status": "success", "message": "Analyzer reset successfully"})


@router.get("/export-csv")
async def export_actigraphy_csv():
    """Export the current metrics history as a CSV file."""
    if not analyzer.metrics_history:
        raise HTTPException(status_code=400, detail="No data available to export")

    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow([
        "timestamp", 
        "motion_intensity", 
        "activity_count", 
        "movement_direction", 
        "acceleration", 
        "energy_expenditure_proxy", 
        "sleep_disruption_score"
    ])
    
    # Rows
    for m in analyzer.metrics_history:
        writer.writerow([
            m.timestamp.isoformat(),
            m.motion_intensity,
            m.activity_count,
            m.movement_direction,
            m.acceleration,
            m.energy_expenditure_proxy,
            m.sleep_disruption_score
        ])
    
    # Reset pointer and prepare response
    output.seek(0)
    filename = f"actigraphy_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/extract-features")
async def extract_features() -> JSONResponse:
    """Extract a feature vector ready for XGBoost model input."""
    stats = analyzer.get_window_statistics()
    features: Dict[str, float] = {
        "actigraphy_motion_intensity_mean": stats.get("mean_motion_intensity", 0.0),
        "actigraphy_motion_intensity_std":  stats.get("std_motion_intensity", 0.0),
        "actigraphy_motion_intensity_max":  stats.get("max_motion_intensity", 0.0),
        "actigraphy_acceleration_mean":     stats.get("mean_acceleration", 0.0),
        "actigraphy_acceleration_max":      stats.get("max_acceleration", 0.0),
        "actigraphy_acceleration_peaks":    float(stats.get("acceleration_peaks", 0)),
        "actigraphy_disruption_score":      stats.get("mean_disruption_score", 0.0),
        "actigraphy_disruption_events":     float(stats.get("disruption_above_threshold", 0)),
        "actigraphy_activity_variability":  stats.get("activity_variability", 0.0),
    }
    return JSONResponse({
        "status": "success",
        "features": features,
        "feature_count": len(features),
        "ready_for_prediction": True,
    })


# ═══════════════════════════════════════════════════════════════════════════════
#  WebSocket Endpoints
# ═══════════════════════════════════════════════════════════════════════════════

@router.websocket("/ws/stream-camera")
async def ws_camera_stream(websocket: WebSocket) -> None:
    """Accept base64-encoded frames from the client; return metrics."""
    await _mgr.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            frame_b64 = payload.get("frame", "")
            frame_data = base64.b64decode(frame_b64)
            nparr = np.frombuffer(frame_data, np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if frame is None:
                await websocket.send_json({"status": "error", "message": "Invalid frame"})
                continue

            metrics = analyzer.process_frame(frame)
            await _mgr.broadcast({"status": "success", **_metrics_response(metrics)})
    except WebSocketDisconnect:
        _mgr.disconnect(websocket)
    except Exception as exc:
        logger.error("ws camera error: %s", exc)
        _mgr.disconnect(websocket)


@router.websocket("/ws/stream-array")
async def ws_array_stream(websocket: WebSocket) -> None:
    """Accept raw sensor arrays (accelerometer, gyro) as synthetic frames."""
    await _mgr.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            if payload.get("type") == "motion_array":
                arr = np.array(payload.get("data", []))
                frame = _array_to_frame(arr)
                metrics = analyzer.process_frame(frame)
                await _mgr.broadcast({"status": "success", **_metrics_response(metrics)})
    except WebSocketDisconnect:
        _mgr.disconnect(websocket)
    except Exception as exc:
        logger.error("ws array error: %s", exc)
        _mgr.disconnect(websocket)



@router.post("/predict-with-actigraphy")
async def predict_osa_with_actigraphy(clinical_data: dict) -> JSONResponse:
    """
    Enhanced OSA prediction combining clinical data with actigraphy.
    
    Request body:
    {
        "age_years": 45,
        "bmi": 32,
        "gender": "Male",
        ... other clinical features ...
    }
    """
    try:
        # Get actigraphy features from current analysis window
        stats = analyzer.get_window_statistics()
        
        actigraphy_features = {
            "actigraphy_motion_intensity_mean": stats.get("mean_motion_intensity", 0.0),
            "actigraphy_motion_intensity_std": stats.get("std_motion_intensity", 0.0),
            "actigraphy_acceleration_mean": stats.get("mean_acceleration", 0.0),
            "actigraphy_acceleration_max": stats.get("max_acceleration", 0.0),
            "actigraphy_acceleration_peaks": float(stats.get("acceleration_peaks", 0)),
            "actigraphy_disruption_score": stats.get("mean_disruption_score", 0.0),
            "actigraphy_disruption_events": float(stats.get("disruption_above_threshold", 0)),
            "actigraphy_activity_variability": stats.get("activity_variability", 0.0),
        }
        
        # Combine with clinical features
        combined_features = integrate_actigraphy_with_osa_prediction(
            clinical_data, 
            actigraphy_features
        )
        
        # Note: The current static model expects only specific clinical features.
        # We perform the prediction using the standard static prediction service,
        # which will filter out the actigraphy features but we return them for the UI.
        from app.services.prediction_service import run_static_prediction
        
        # Prepare the request for run_static_prediction (it expects a dict that 
        # matches StaticPredictionRequest)
        prediction_result = run_static_prediction(clinical_data)
        
        return JSONResponse({
            "status": "success",
            "clinical_prediction": prediction_result.model_dump(),
            "actigraphy_features": actigraphy_features,
            "combined_feature_vector": combined_features,
            "analysis_window_seconds": analyzer.window_size
        })
    
    except Exception as e:
        logger.exception("Error in predict-with-actigraphy")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)}
        )


# ── helpers ─────────────────────────────────────────────────────────────────────

def _metrics_dict(m: ActigraphyMetrics) -> dict:
    return {
        "motion_intensity": float(m.motion_intensity),
        "activity_count": int(m.activity_count),
        "movement_direction": m.movement_direction,
        "acceleration": float(m.acceleration),
        "energy_expenditure_proxy": float(m.energy_expenditure_proxy),
        "sleep_disruption_score": float(m.sleep_disruption_score),
    }


def _metrics_response(m: ActigraphyMetrics) -> dict:
    return {"timestamp": m.timestamp.isoformat(), "metrics": _metrics_dict(m)}


def _array_to_frame(data: np.ndarray, w: int = 640, h: int = 480) -> np.ndarray:
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    if data.size == 0:
        return frame
    normed = ((data - data.min()) / (data.ptp() + 1e-6) * 255).astype(np.uint8)
    if data.ndim == 1:
        step = max(1, len(normed) // w)
        for i, v in enumerate(normed[::step]):
            if i < w:
                y = h - int(v * h / 256)
                cv2.circle(frame, (i, y), 2, (0, 255, 0), -1)
    return frame


def format_metrics_for_prediction(m: ActigraphyMetrics) -> dict:
    """Slim feature dict for direct model integration."""
    return {
        "actigraphy_motion_intensity": m.motion_intensity,
        "actigraphy_acceleration": m.acceleration,
        "actigraphy_energy": m.energy_expenditure_proxy,
        "actigraphy_disruption": m.sleep_disruption_score,
    }


def integrate_actigraphy_with_osa_prediction(
    clinical: dict, actigraphy: dict
) -> dict:
    """Merge clinical + actigraphy features into a single feature vector."""
    combined = clinical.copy()
    combined.update(actigraphy)
    return combined

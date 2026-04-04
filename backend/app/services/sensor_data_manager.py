"""
Sensor Data Manager
=====================
Unified facade that manages both HRV and Actinography processors,
handles data synchronisation between the two streams, validates
signal quality, and drives CSV export.
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import settings
from app.services.hrv_processor import HRVProcessor
from app.services.actinography_processor import ActinographyProcessor
from app.utils.csv_exporter import CSVExporter, COMBINED_COLUMNS

logger = logging.getLogger(__name__)


class SensorDataManager:
    """Orchestrates multi-stream physiological data acquisition and processing.

    Maintains circular buffers for both PPG and accelerometer streams so
    callers can push new samples in real-time and pull feature windows
    on demand.

    Parameters
    ----------
    session_id: Unique identifier for the recording session.
    ppg_fs: PPG sampling frequency (Hz).
    accel_fs: Accelerometer sampling frequency (Hz).
    buffer_duration_sec: Size of circular buffer (seconds per stream).
    min_quality: Minimum quality score to mark a window as VALID.
    export_dir: Directory for CSV exports.
    """

    def __init__(
        self,
        session_id: str = "session",
        ppg_fs: float = 100.0,
        accel_fs: float = 50.0,
        buffer_duration_sec: float = 300.0,  # 5 minutes
        min_quality: float = 0.70,
        export_dir: str = "exports",
    ) -> None:
        self.session_id = session_id
        self.ppg_fs = ppg_fs
        self.accel_fs = accel_fs
        self.min_quality = min_quality

        # Circular buffers
        ppg_capacity = int(ppg_fs * buffer_duration_sec)
        accel_capacity = int(accel_fs * buffer_duration_sec)
        self._ppg_t: Deque[float] = deque(maxlen=ppg_capacity)
        self._ppg_x: Deque[float] = deque(maxlen=ppg_capacity)
        self._accel_t: Deque[float] = deque(maxlen=accel_capacity)
        self._accel_ax: Deque[float] = deque(maxlen=accel_capacity)
        self._accel_ay: Deque[float] = deque(maxlen=accel_capacity)
        self._accel_az: Deque[float] = deque(maxlen=accel_capacity)

        # Processors
        self.hrv_proc = HRVProcessor(
            fs=ppg_fs,
            window_size_sec=settings.hrv_window_size_sec,
            window_overlap_pct=settings.hrv_window_overlap_pct,
            filter_low_hz=settings.hrv_filter_low_hz,
            filter_high_hz=settings.hrv_filter_high_hz,
            filter_order=settings.hrv_filter_order,
            min_rr_ms=settings.hrv_min_rr_ms,
            max_rr_ms=settings.hrv_max_rr_ms,
        )
        self.actin_proc = ActinographyProcessor(
            fs=accel_fs,
            window_size_sec=settings.actin_window_size_sec,
            window_overlap_pct=settings.actin_window_overlap_pct,
            movement_threshold_g=settings.actin_movement_threshold_g,
            arousal_threshold_sd=settings.actin_arousal_threshold_sd,
        )
        self.exporter = CSVExporter(export_dir=export_dir)

        # Cached results
        self._hrv_rows: List[Dict[str, Any]] = []
        self._actin_rows: List[Dict[str, Any]] = []

    # ──────────────────────────────────────────────────────────────────────────
    # Stream Registration (real-time push)
    # ──────────────────────────────────────────────────────────────────────────

    def push_ppg_sample(self, timestamp_ms: float, intensity: float) -> None:
        """Append a single PPG sample to the circular buffer."""
        self._ppg_t.append(timestamp_ms)
        self._ppg_x.append(intensity)

    def push_accel_sample(
        self,
        timestamp_ms: float,
        ax: float,
        ay: float,
        az: float,
    ) -> None:
        """Append a single accelerometer sample to the circular buffer."""
        self._accel_t.append(timestamp_ms)
        self._accel_ax.append(ax)
        self._accel_ay.append(ay)
        self._accel_az.append(az)

    # ──────────────────────────────────────────────────────────────────────────
    # Batch Registration
    # ──────────────────────────────────────────────────────────────────────────

    def register_ppg_batch(
        self,
        timestamps_ms: List[float],
        intensities: List[float],
    ) -> None:
        for t, x in zip(timestamps_ms, intensities):
            self.push_ppg_sample(t, x)

    def register_accel_batch(
        self,
        timestamps_ms: List[float],
        ax_list: List[float],
        ay_list: List[float],
        az_list: List[float],
    ) -> None:
        for t, ax, ay, az in zip(timestamps_ms, ax_list, ay_list, az_list):
            self.push_accel_sample(t, ax, ay, az)

    # ──────────────────────────────────────────────────────────────────────────
    # Processing
    # ──────────────────────────────────────────────────────────────────────────

    def process_hrv(self) -> List[Dict[str, Any]]:
        """Process all buffered PPG data and return HRV feature windows."""
        if len(self._ppg_t) < 10:
            logger.warning("[%s] Insufficient PPG data for HRV processing.", self.session_id)
            return []
        rows = self.hrv_proc.process_batch(
            list(self._ppg_t), list(self._ppg_x), self.session_id
        )
        self._hrv_rows.extend(rows)
        return rows

    def process_actinography(self) -> List[Dict[str, Any]]:
        """Process all buffered accelerometer data and return actinography windows."""
        if len(self._accel_t) < 10:
            logger.warning("[%s] Insufficient accel data for actinography.", self.session_id)
            return []
        rows = self.actin_proc.process_batch(
            list(self._accel_t),
            list(self._accel_ax),
            list(self._accel_ay),
            list(self._accel_az),
            self.session_id,
        )
        self._actin_rows.extend(rows)
        return rows

    def process_all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Process both streams and return a dict with keys 'hrv' and 'actinography'."""
        return {
            "hrv": self.process_hrv(),
            "actinography": self.process_actinography(),
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Data Synchronisation
    # ──────────────────────────────────────────────────────────────────────────

    def synchronize_streams(self) -> List[Dict[str, Any]]:
        """Merge HRV and Actinography rows matched by window timestamp.

        Rows are matched by ``window_id`` order.  Returns combined rows.
        """
        hrv = self._hrv_rows
        actin = self._actin_rows
        combined: List[Dict[str, Any]] = []

        min_len = min(len(hrv), len(actin))
        for i in range(min_len):
            h = hrv[i]
            a = actin[i]
            quality = (
                h.get("signal_quality_score", 1.0) +
                a.get("signal_quality_score", 1.0)
            ) / 2.0
            row: Dict[str, Any] = {
                "timestamp_iso8601": h.get("timestamp_iso8601", a.get("timestamp_iso8601", "")),
                "heart_rate": h.get("heart_rate_mean", 0.0),
                "sdnn": h.get("sdnn", 0.0),
                "rmssd": h.get("rmssd", 0.0),
                "pnn50": h.get("pnn50", 0.0),
                "lf_hf_ratio": h.get("lf_hf_ratio", 0.0),
                "total_activity_count": a.get("total_activity_count", 0.0),
                "mean_acceleration": a.get("mean_acceleration", 0.0),
                "activity_level": a.get("activity_level_class", "UNKNOWN"),
                "immobility_index": a.get("immobility_index", 0.0),
                "dfa_alpha1": h.get("dfa_alpha1", 1.0),
                "sample_entropy": h.get("sample_entropy", 0.0),
                "postural_change_frequency": a.get("postural_change_frequency", 0.0),
                "combined_quality_score": float(round(quality, 4)),
            }
            combined.append(row)

        return combined

    # ──────────────────────────────────────────────────────────────────────────
    # Quality Validation
    # ──────────────────────────────────────────────────────────────────────────

    def validate_data_quality(self) -> Dict[str, Any]:
        """Return a quality summary report for the current session."""
        hrv_valid = [r for r in self._hrv_rows
                     if r.get("signal_quality_score", 0) >= self.min_quality]
        actin_valid = [r for r in self._actin_rows
                       if r.get("signal_quality_score", 0) >= self.min_quality]

        hrv_q = [r["signal_quality_score"] for r in self._hrv_rows
                 if "signal_quality_score" in r]
        actin_q = [r["signal_quality_score"] for r in self._actin_rows
                   if "signal_quality_score" in r]

        mean_hrv_q = float(np.mean(hrv_q)) if hrv_q else 0.0
        mean_actin_q = float(np.mean(actin_q)) if actin_q else 0.0
        overall = (mean_hrv_q + mean_actin_q) / 2.0

        recs = []
        if mean_hrv_q < 0.70:
            recs.append("PPG signal quality is low – check sensor contact and lighting.")
        if mean_actin_q < 0.70:
            recs.append("Accelerometer signal out-of-range – check device placement.")
        if not recs:
            recs.append("Signal quality is acceptable.")

        return {
            "session_id": self.session_id,
            "hrv_windows_valid": len(hrv_valid),
            "hrv_windows_total": len(self._hrv_rows),
            "actin_windows_valid": len(actin_valid),
            "actin_windows_total": len(self._actin_rows),
            "mean_hrv_quality": float(round(mean_hrv_q, 4)),
            "mean_actin_quality": float(round(mean_actin_q, 4)),
            "overall_quality": float(round(overall, 4)),
            "recommendations": recs,
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Export
    # ──────────────────────────────────────────────────────────────────────────

    def export_to_csv(
        self,
        export_type: str = "combined",
        filename: Optional[str] = None,
    ) -> str:
        """Export cached results to CSV.  Returns the output file path."""
        if export_type == "hrv":
            return self.exporter.export_hrv_metrics(self._hrv_rows, filename)
        if export_type == "actinography":
            return self.exporter.export_actinography_metrics(self._actin_rows, filename)
        # Combined (default)
        combined = self.synchronize_streams()
        return self.exporter.export_combined_features(combined, filename)

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    def get_hrv_results(self) -> List[Dict[str, Any]]:
        return list(self._hrv_rows)

    def get_actin_results(self) -> List[Dict[str, Any]]:
        return list(self._actin_rows)

    def reset(self) -> None:
        """Clear all buffers and cached results (new session)."""
        for buf in (self._ppg_t, self._ppg_x, self._accel_t,
                    self._accel_ax, self._accel_ay, self._accel_az):
            buf.clear()
        self._hrv_rows.clear()
        self._actin_rows.clear()
        logger.info("[%s] Session reset.", self.session_id)

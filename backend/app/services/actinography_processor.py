"""
Actinography Processor Service
================================
End-to-end pipeline: raw 3-axis accelerometer data →
preprocessing → feature extraction → sliding-window metrics.

Design decisions
----------------
* High-pass filter removes gravity (0.1–0.5 Hz cut-off).
* All metrics are computed per 60-second window with 50% overlap.
* Activity classification uses dual criteria (magnitude + movement %).
* Sleep-specific metrics (jerk, arousal count, immobility, postural changes)
  are designed specifically for OSA context.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.utils.signal_processing import butterworth_filter, resample_timeseries
from app.utils.actinography_calculations import (
    classify_activity_level,
    compute_activity_count,
    compute_axis_dominance,
    compute_jerk,
    compute_magnitude,
    compute_movement_metrics,
    compute_sleep_metrics,
)

logger = logging.getLogger(__name__)


class ActinographyProcessor:
    """3-axis accelerometer → actinography feature extractor.

    Parameters
    ----------
    fs: Sensor sampling frequency (Hz).
    window_size_sec: Analysis window (seconds).
    window_overlap_pct: Overlap between windows (0–100 %).
    movement_threshold_g: Acceleration threshold for movement detection.
    arousal_threshold_sd: Multiples of std marking arousal events.
    gravity_g: Gravity value (1.0 for g units, 9.81 for m/s²).
    """

    def __init__(
        self,
        fs: float = 50.0,
        window_size_sec: float = 60.0,
        window_overlap_pct: float = 50.0,
        movement_threshold_g: float = 0.05,
        arousal_threshold_sd: float = 2.0,
        gravity_g: float = 1.0,
    ) -> None:
        self.fs = fs
        self.window_size_sec = window_size_sec
        self.window_step_sec = window_size_sec * (1.0 - window_overlap_pct / 100.0)
        self.movement_threshold_g = movement_threshold_g
        self.arousal_threshold_sd = arousal_threshold_sd
        self.gravity_g = gravity_g

    # ──────────────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────────────

    def process_batch(
        self,
        timestamps_ms: List[float],
        ax_list: List[float],
        ay_list: List[float],
        az_list: List[float],
        session_id: str = "session",
    ) -> List[Dict[str, Any]]:
        """Process a batch of accelerometer samples.

        Parameters
        ----------
        timestamps_ms: Sample timestamps (ms since epoch).
        ax_list, ay_list, az_list: Tri-axial acceleration (g).

        Returns
        -------
        List of actinography metric dicts, one per window.
        """
        t = np.asarray(timestamps_ms, dtype=np.float64)
        ax = np.asarray(ax_list, dtype=np.float64)
        ay = np.asarray(ay_list, dtype=np.float64)
        az = np.asarray(az_list, dtype=np.float64)

        # Preprocess: high-pass filter + magnitude
        ax_f, ay_f, az_f = self.preprocess_accelerometer(ax, ay, az)
        magnitude = compute_magnitude(ax_f, ay_f, az_f, high_pass_filtered=True)

        # Sliding window
        window_samples = int(self.window_size_sec * self.fs)
        step_samples = max(1, int(self.window_step_sec * self.fs))

        results: List[Dict[str, Any]] = []
        start = 0
        window_id = 0

        while start + window_samples <= len(magnitude):
            slc = slice(start, start + window_samples)
            row = self.get_actinography_window(
                magnitude[slc],
                ax_f[slc],
                ay_f[slc],
                az_f[slc],
                ts_ms=t[start],
                window_id=window_id,
                session_id=session_id,
            )
            results.append(row)
            start += step_samples
            window_id += 1

        # Handle last partial window if big enough
        remaining = len(magnitude) - start
        if remaining >= window_samples // 4 and remaining > 0:
            slc = slice(start, len(magnitude))
            row = self.get_actinography_window(
                magnitude[slc], ax_f[slc], ay_f[slc], az_f[slc],
                ts_ms=t[start], window_id=window_id, session_id=session_id,
            )
            results.append(row)

        logger.info("[%s] Processed %d actinography windows.", session_id, len(results))
        return results

    def get_actinography_window(
        self,
        magnitude: np.ndarray,
        ax: np.ndarray,
        ay: np.ndarray,
        az: np.ndarray,
        ts_ms: Optional[float] = None,
        window_id: int = 0,
        session_id: str = "session",
    ) -> Dict[str, Any]:
        """Compute all actinography metrics for a single window.

        Returns a flat dict matching the CSV export schema.
        """
        magnitude = np.asarray(magnitude, dtype=np.float64)
        n = len(magnitude)

        # Core movement metrics
        mvt = compute_movement_metrics(
            magnitude, self.fs, threshold_g=self.movement_threshold_g
        )

        # Axis dominance (posture indicator)
        dominance = compute_axis_dominance(ax, ay, az)

        # Activity level classification
        activity_level = classify_activity_level(
            mvt["mean_acceleration"],
            mvt["movement_duration_percent"],
        )

        # Sleep-specific metrics
        sleep = compute_sleep_metrics(
            magnitude, ax, ay, az,
            self.fs,
            immobility_threshold_g=self.movement_threshold_g,
            arousal_threshold_sd=self.arousal_threshold_sd,
        )

        # Signal quality: flag if range check fails (> 8g)
        max_mag = mvt["peak_acceleration"]
        quality_score = 1.0 if max_mag <= 8.0 else 0.5
        data_validity = "VALID" if quality_score >= 0.7 else "OUT_OF_RANGE"

        ts_iso = self._ms_to_iso(ts_ms)

        return {
            "session_id": session_id,
            "timestamp_iso8601": ts_iso,
            "window_id": window_id,
            "sample_count": n,
            **mvt,
            **dominance,
            "activity_level_class": activity_level,
            **sleep,
            "signal_quality_score": float(round(quality_score, 4)),
            "data_validity": data_validity,
            "notes": "OK" if data_validity == "VALID" else "Acceleration out of range",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Signal Processing
    # ──────────────────────────────────────────────────────────────────────────

    def preprocess_accelerometer(
        self,
        ax: np.ndarray,
        ay: np.ndarray,
        az: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Apply high-pass filter to each axis to remove gravity component.

        Cut-off: 0.1 Hz (4th-order Butterworth), zero-phase.
        """
        def _hp(x: np.ndarray) -> np.ndarray:
            try:
                return butterworth_filter(x, fs=self.fs, lowcut=0.1, order=4)
            except Exception as exc:
                logger.warning("High-pass filter failed: %s – using raw.", exc)
                return x - np.mean(x)

        return _hp(ax), _hp(ay), _hp(az)

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _ms_to_iso(ts_ms: Optional[float]) -> str:
        if ts_ms is None:
            return datetime.now(timezone.utc).isoformat()
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()

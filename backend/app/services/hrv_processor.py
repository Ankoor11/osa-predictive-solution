"""
HRV Processor Service
======================
End-to-end pipeline: raw PPG ADC values → cleaned signal →
R-peak detection → RR intervals → HRV feature window.

Design decisions
----------------
* Stateless per call: all state is passed in via arguments.
* Preprocessing steps (normalise → detrend → band-pass → smooth) match
  clinical PPG preprocessing pipelines.
* Peak detection uses scipy.signal.find_peaks with adaptive height threshold.
* RR outlier rejection uses MedianAbsoluteDeviation (MAD, factor 3).
* Missing RR intervals after rejection are cubic-spline interpolated.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import find_peaks
from scipy import interpolate as sp_interp

from app.utils.signal_processing import (
    butterworth_filter,
    detrend_signal,
    interpolate_nans,
    moving_average,
    normalize_signal,
    compute_snr,
)
from app.utils.hrv_calculations import (
    compute_frequency_domain,
    compute_nonlinear_metrics,
    compute_time_domain,
)

logger = logging.getLogger(__name__)


class HRVProcessor:
    """PPG → HRV feature extractor.

    Parameters
    ----------
    fs: Sampling frequency of the PPG sensor (Hz).
    window_size_sec: Analysis window duration (seconds).
    window_overlap_pct: Overlap between consecutive windows (0–100 %).
    filter_low_hz: Butterworth band-pass lower cut-off (Hz).
    filter_high_hz: Butterworth band-pass upper cut-off (Hz).
    filter_order: Butterworth filter order.
    min_rr_ms: Minimum valid RR interval (ms) – corresponds to max HR.
    max_rr_ms: Maximum valid RR interval (ms) – corresponds to min HR.
    min_rr_per_window: Reject window if fewer valid RR intervals remain.
    """

    def __init__(
        self,
        fs: float = 100.0,
        window_size_sec: float = 60.0,
        window_overlap_pct: float = 50.0,
        filter_low_hz: float = 0.4,
        filter_high_hz: float = 4.0,
        filter_order: int = 4,
        min_rr_ms: float = 300.0,
        max_rr_ms: float = 2000.0,
        min_rr_per_window: int = 40,
    ) -> None:
        self.fs = fs
        self.window_size_sec = window_size_sec
        self.window_step_sec = window_size_sec * (1.0 - window_overlap_pct / 100.0)
        self.filter_low_hz = filter_low_hz
        self.filter_high_hz = filter_high_hz
        self.filter_order = filter_order
        self.min_rr_ms = min_rr_ms
        self.max_rr_ms = max_rr_ms
        self.min_rr_per_window = min_rr_per_window

    # ──────────────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────────────

    def process_batch(
        self,
        timestamps_ms: List[float],
        intensities: List[float],
        session_id: str = "session",
    ) -> List[Dict[str, Any]]:
        """Process a batch of PPG samples and return per-window HRV feature rows.

        Parameters
        ----------
        timestamps_ms: Sample timestamps in milliseconds since epoch.
        intensities: Raw ADC light-intensity values (12-bit or 8-bit).

        Returns
        -------
        List of HRV metric dicts, one per analysis window.
        """
        t = np.asarray(timestamps_ms, dtype=np.float64)
        x = np.asarray(intensities, dtype=np.float64)

        # 1. Preprocess signal
        x_clean, quality_score = self.preprocess_ppg_signal(x)

        # 2. Detect R-peaks (heartbeat peaks in PPG)
        peaks = self.detect_r_peaks(x_clean)

        # 3. Compute RR intervals (ms) and timestamps
        if len(peaks) < 2:
            logger.warning("[%s] Fewer than 2 peaks detected – cannot compute HRV.", session_id)
            return []

        peak_times_ms = t[peaks]
        rr_intervals = np.diff(peak_times_ms)

        # 4. Outlier rejection via MAD
        rr_clean, rr_times = self._reject_rr_outliers(rr_intervals, peak_times_ms[:-1])

        # 5. Sliding windows over the RR series
        results: List[Dict[str, Any]] = []
        window_samples = self.window_size_sec * (self.fs / np.mean(rr_clean / 1000.0)
                                                  if len(rr_clean) > 0 else self.fs)
        step_beats = max(1, int(window_samples * (1.0 - 0.5)))

        window_size_beats = max(self.min_rr_per_window, int(len(rr_clean) * 0.2))
        start = 0
        window_id = 0

        while start + window_size_beats <= len(rr_clean):
            rr_win = rr_clean[start : start + window_size_beats]
            t_win = rr_times[start : start + window_size_beats]

            row = self.get_hrv_window(
                rr_win,
                t_win,
                window_id=window_id,
                session_id=session_id,
                quality_score=quality_score,
                total_peaks=len(peaks),
            )
            if row is not None:
                results.append(row)

            start += step_beats
            window_id += 1

        logger.info("[%s] Processed %d HRV windows from %d RR intervals.",
                    session_id, len(results), len(rr_clean))
        return results

    def get_hrv_window(
        self,
        rr_ms: np.ndarray,
        timestamps_ms: Optional[np.ndarray] = None,
        *,
        window_id: int = 0,
        session_id: str = "session",
        quality_score: float = 1.0,
        total_peaks: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """Compute HRV metrics for a single window of RR intervals.

        Returns None if the window has insufficient data.
        """
        rr_ms = np.asarray(rr_ms, dtype=np.float64)
        if len(rr_ms) < self.min_rr_per_window:
            logger.debug("Window %d skipped: only %d RR intervals.", window_id, len(rr_ms))
            return None

        time_metrics = compute_time_domain(rr_ms)
        freq_metrics = compute_frequency_domain(rr_ms, timestamps_ms)
        nonlinear_metrics = compute_nonlinear_metrics(rr_ms)

        ts_iso = self._ms_to_iso(timestamps_ms[0] if timestamps_ms is not None and len(timestamps_ms) > 0 else None)

        return {
            "session_id": session_id,
            "timestamp_iso8601": ts_iso,
            "window_id": window_id,
            "sample_count": len(rr_ms),
            **time_metrics,
            **freq_metrics,
            **nonlinear_metrics,
            "signal_quality_score": round(quality_score, 4),
            "data_validity": "VALID" if quality_score >= 0.70 else "LOW_QUALITY",
            "notes": "OK" if quality_score >= 0.70 else "Low signal quality",
        }

    # ──────────────────────────────────────────────────────────────────────────
    # Signal Processing
    # ──────────────────────────────────────────────────────────────────────────

    def preprocess_ppg_signal(
        self, x: np.ndarray
    ) -> Tuple[np.ndarray, float]:
        """Full preprocessing pipeline for raw PPG intensity signal.

        Steps: normalise → detrend → band-pass filter → moving average.

        Returns
        -------
        (cleaned_signal, quality_score)
        """
        x = np.asarray(x, dtype=np.float64)

        # Step 1: Normalise to [0, 1]
        x_norm = normalize_signal(x, method="minmax")

        # Step 2: Polynomial detrend (degree 3 to remove slow drift)
        x_detrended = detrend_signal(x_norm, degree=3)

        # Step 3: Butterworth band-pass filter
        try:
            x_filtered = butterworth_filter(
                x_detrended,
                fs=self.fs,
                lowcut=self.filter_low_hz,
                highcut=self.filter_high_hz,
                order=self.filter_order,
            )
        except Exception as exc:
            logger.warning("Band-pass filter failed (%s) – using detrended signal.", exc)
            x_filtered = x_detrended

        # Step 4: Moving average smoothing (5-sample window)
        x_smooth = moving_average(x_filtered, window=5)

        # Estimate quality from SNR
        temp_peaks, _ = find_peaks(x_smooth, distance=max(1, int(self.fs * 0.4)))
        quality_score = compute_snr(x_smooth, temp_peaks)

        return x_smooth, quality_score

    def detect_r_peaks(self, ppg_clean: np.ndarray) -> np.ndarray:
        """Detect heartbeat peaks in a cleaned PPG signal.

        Parameters
        ----------
        ppg_clean: Preprocessed (filtered + detrended) PPG signal.

        Returns
        -------
        Array of peak indices.
        """
        ppg_clean = np.asarray(ppg_clean, dtype=np.float64)

        # Adaptive height threshold
        height_threshold = np.mean(ppg_clean) + 0.5 * np.std(ppg_clean)

        # Distance constraints (40–200 bpm)
        min_distance = max(1, int(self.fs * 60.0 / 200.0))  # max bpm
        max_distance_samples = int(self.fs * 60.0 / 40.0)    # min bpm (for prominence)

        peaks, props = find_peaks(
            ppg_clean,
            height=height_threshold,
            distance=min_distance,
        )
        return peaks

    def _reject_rr_outliers(
        self,
        rr_ms: np.ndarray,
        peak_times_ms: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Remove RR intervals outside physiological bounds and MAD ±3 window.

        Rejected positions are filled with cubic-spline interpolation to avoid
        gaps in the time series.
        """
        rr = np.asarray(rr_ms, dtype=np.float64).copy()
        t = np.asarray(peak_times_ms, dtype=np.float64)

        # Hard bounds
        out_of_range = (rr < self.min_rr_ms) | (rr > self.max_rr_ms)
        rr[out_of_range] = np.nan

        # MAD-based outlier rejection
        valid = rr[~np.isnan(rr)]
        if len(valid) > 0:
            median_rr = np.median(valid)
            mad = np.median(np.abs(valid - median_rr))
            lower, upper = median_rr - 3 * mad, median_rr + 3 * mad
            outliers = (rr < lower) | (rr > upper)
            rr[outliers] = np.nan

        # Interpolate NaNs
        rr = interpolate_nans(rr)

        return rr, t

    @staticmethod
    def _ms_to_iso(ts_ms: Optional[float]) -> str:
        if ts_ms is None:
            return datetime.now(timezone.utc).isoformat()
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()

"""
Feature Extraction – Time-Series Physiological Signals
=======================================================
All functions are pure (no side effects, no global state) and fully
unit-testable.  The pipeline:

  raw frames → ``extract_window_features()`` → window feature dict
  list of window dicts → ``aggregate_window_features()`` → model input row

Key computed quantities
-----------------------
* ``mean_hr``, ``std_hr`` – heart-rate statistics
* ``rmssd``  – root mean square of successive RR differences (HRV measure)
* ``sdnn``   – standard deviation of RR intervals (overall HRV)
* ``pnn50``  – fraction of successive RR differences > 50 ms
* ``movement_intensity`` – RMS of the 3-axis accel vector (magnitude)
* ``movement_variance``  – variance of movement magnitude
* ``spikes_count``       – number of HR readings above ``spike_threshold``
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from app.core.config import settings


# ─── Per-window feature extraction ─────────────────────────────────────────────

def extract_window_features(
    heart_rates: Sequence[float],
    rr_intervals: Sequence[float],
    accel_x: Sequence[float],
    accel_y: Sequence[float],
    accel_z: Sequence[float],
    spike_threshold: float = settings.hr_spike_threshold,
) -> Dict[str, float]:
    """Compute physiological features for a single analysis window.

    Parameters
    ----------
    heart_rates:
        Heart rate readings in bpm.
    rr_intervals:
        RR interval values in milliseconds.
    accel_x, accel_y, accel_z:
        Tri-axial accelerometer readings in m/s².
    spike_threshold:
        Beats-per-minute above which a reading counts as a HR spike.

    Returns
    -------
    dict
        Mapping of feature name to scalar value.

    Raises
    ------
    ValueError
        If any input sequence is empty.
    """
    hrs = np.asarray(heart_rates, dtype=np.float64)
    rrs = np.asarray(rr_intervals, dtype=np.float64)
    ax = np.asarray(accel_x, dtype=np.float64)
    ay = np.asarray(accel_y, dtype=np.float64)
    az = np.asarray(accel_z, dtype=np.float64)

    if len(hrs) == 0 or len(rrs) == 0:
        raise ValueError("heart_rates and rr_intervals must not be empty")

    # ── Heart-rate features ──────────────────────────────────────────────────
    mean_hr = float(np.mean(hrs))
    std_hr = float(np.std(hrs, ddof=1)) if len(hrs) > 1 else 0.0
    min_hr = float(np.min(hrs))
    max_hr = float(np.max(hrs))
    hr_range = max_hr - min_hr
    hr_median = float(np.median(hrs))
    q25_hr, q75_hr = float(np.percentile(hrs, 25)), float(np.percentile(hrs, 75))
    hr_iqr = q75_hr - q25_hr

    hr_diff = np.diff(hrs)
    hr_diff_mean = float(np.mean(hr_diff)) if len(hr_diff) else 0.0
    hr_diff_std = float(np.std(hr_diff, ddof=1)) if len(hr_diff) > 1 else 0.0
    hr_crossings = int(np.sum(hr_diff != 0))

    # HR spikes: samples above threshold
    spikes_count = int(np.sum(hrs > spike_threshold))

    # Brady-cardia proxy: samples below 50 bpm
    bradycard = int(np.sum(hrs < 50))

    # ── HRV features (from RR intervals) ────────────────────────────────────
    rr_diff = np.diff(rrs)
    rmssd = float(np.sqrt(np.mean(rr_diff ** 2))) if len(rr_diff) else 0.0
    sdnn = float(np.std(rrs, ddof=1)) if len(rrs) > 1 else 0.0
    pnn50 = float(np.sum(np.abs(rr_diff) > 50) / len(rr_diff)) if len(rr_diff) else 0.0

    rmssd_min = float(np.min(np.abs(rr_diff))) if len(rr_diff) else 0.0
    rmssd_max = float(np.max(np.abs(rr_diff))) if len(rr_diff) else 0.0
    rmssd_range = rmssd_max - rmssd_min
    rmssd_median = float(np.median(np.abs(rr_diff))) if len(rr_diff) else 0.0
    rmssd_q25 = float(np.percentile(np.abs(rr_diff), 25)) if len(rr_diff) else 0.0
    rmssd_q75 = float(np.percentile(np.abs(rr_diff), 75)) if len(rr_diff) else 0.0
    rmssd_iqr = rmssd_q75 - rmssd_q25

    rr_diff2 = np.diff(np.abs(rr_diff)) if len(rr_diff) > 1 else np.array([0.0])
    rmssd_diff_mean = float(np.mean(rr_diff2))
    rmssd_diff_std = float(np.std(rr_diff2, ddof=1)) if len(rr_diff2) > 1 else 0.0
    rmssd_crossings = int(np.sum(np.diff(np.sign(rr_diff)) != 0)) if len(rr_diff) > 1 else 0

    # ── Movement / actigraphy features ───────────────────────────────────────
    # Subtract gravity component from Z (assume device upright, gravity ≈ 9.81)
    az_corrected = az - 9.81
    magnitude = np.sqrt(ax ** 2 + ay ** 2 + az_corrected ** 2)

    movement_intensity = float(np.sqrt(np.mean(magnitude ** 2)))  # RMS
    movement_variance = float(np.var(magnitude, ddof=1)) if len(magnitude) > 1 else 0.0
    movement_mean = float(np.mean(magnitude))
    movement_std = float(np.std(magnitude, ddof=1)) if len(magnitude) > 1 else 0.0
    movement_min = float(np.min(magnitude))
    movement_max = float(np.max(magnitude))
    movement_range = movement_max - movement_min
    movement_median = float(np.median(magnitude))
    mov_q25 = float(np.percentile(magnitude, 25))
    mov_q75 = float(np.percentile(magnitude, 75))
    mov_iqr = mov_q75 - mov_q25

    mag_diff = np.diff(magnitude)
    movement_diff_mean = float(np.mean(mag_diff)) if len(mag_diff) else 0.0
    movement_diff_std = float(np.std(mag_diff, ddof=1)) if len(mag_diff) > 1 else 0.0
    movement_crossings = int(np.sum(np.diff(np.sign(mag_diff)) != 0)) if len(mag_diff) > 1 else 0

    # Movement energy (sum of squared magnitudes)
    mov_energy = float(np.sum(magnitude ** 2))

    # ── Cross-signal features ─────────────────────────────────────────────────
    hr_rmssd_ratio = mean_hr / (rmssd + 1e-6)

    corr_value = 0.0
    if len(hrs) > 1 and len(magnitude) == len(hrs):
        hr_z = (hrs - np.mean(hrs)) / (np.std(hrs) + 1e-9)
        mv_z = (magnitude - np.mean(magnitude)) / (np.std(magnitude) + 1e-9)
        corr_value = float(np.mean(hr_z * mv_z))

    active_epochs = int(np.sum(magnitude > 0.05))

    return {
        # HR
        "hr_mean": mean_hr,
        "hr_std": std_hr,
        "hr_min": min_hr,
        "hr_max": max_hr,
        "hr_range": hr_range,
        "hr_median": hr_median,
        "hr_q25": q25_hr,
        "hr_q75": q75_hr,
        "hr_iqr": hr_iqr,
        "hr_diff_mean": hr_diff_mean,
        "hr_diff_std": hr_diff_std,
        "hr_crossings": hr_crossings,
        # HRV / RMSSD
        "rmssd_mean": rmssd,
        "rmssd_std": rmssd_diff_std,
        "rmssd_min": rmssd_min,
        "rmssd_max": rmssd_max,
        "rmssd_range": rmssd_range,
        "rmssd_median": rmssd_median,
        "rmssd_q25": rmssd_q25,
        "rmssd_q75": rmssd_q75,
        "rmssd_iqr": rmssd_iqr,
        "rmssd_diff_mean": rmssd_diff_mean,
        "rmssd_diff_std": rmssd_diff_std,
        "rmssd_crossings": rmssd_crossings,
        "rmssd_rmssd": rmssd ** 2,
        "pNN50_proxy": pnn50,
        "sdnn_proxy": sdnn,
        # Movement
        "movement_mean": movement_mean,
        "movement_std": movement_std,
        "movement_min": movement_min,
        "movement_max": movement_max,
        "movement_range": movement_range,
        "movement_median": movement_median,
        "movement_q25": mov_q25,
        "movement_q75": mov_q75,
        "movement_iqr": mov_iqr,
        "movement_diff_mean": movement_diff_mean,
        "movement_diff_std": movement_diff_std,
        "movement_crossings": movement_crossings,
        "mov_magnitude_mean": movement_mean,
        "mov_magnitude_std": movement_std,
        "mov_magnitude_min": movement_min,
        "mov_magnitude_max": movement_max,
        "mov_magnitude_range": movement_range,
        "mov_magnitude_median": movement_median,
        "mov_magnitude_q25": mov_q25,
        "mov_magnitude_q75": mov_q75,
        "mov_magnitude_iqr": mov_iqr,
        "mov_magnitude_diff_mean": movement_diff_mean,
        "mov_magnitude_diff_std": movement_diff_std,
        "mov_magnitude_crossings": movement_crossings,
        "mov_energy": mov_energy,
        # HR spikes / brady
        "hr_spikes": spikes_count,
        "hr_bradycard": bradycard,
        # Cross-signal
        "hr_rmssd_ratio": hr_rmssd_ratio,
        "hr_mov_corr": corr_value,
        "active_epochs": active_epochs,
        # Convenience aliases used by the response model
        "mean_hr": mean_hr,
        "std_hr": std_hr,
        "rmssd": rmssd,
        "sdnn": sdnn,
        "pnn50": pnn50,
        "movement_intensity": movement_intensity,
        "movement_variance": movement_variance,
        "spikes_count": spikes_count,
    }


def aggregate_window_features(window_feature_list: List[Dict[str, float]]) -> Dict[str, float]:
    """Aggregate per-window feature dicts into a single row for the TS model.

    Strategy: mean across all windows for most features.

    Parameters
    ----------
    window_feature_list:
        Non-empty list of dicts returned by ``extract_window_features``.

    Returns
    -------
    dict
        Single feature row with all keys set to their cross-window mean.
    """
    if not window_feature_list:
        raise ValueError("window_feature_list must not be empty")

    all_keys = window_feature_list[0].keys()
    aggregated: Dict[str, float] = {}
    for key in all_keys:
        values = [w[key] for w in window_feature_list if key in w]
        aggregated[key] = float(np.mean(values)) if values else 0.0

    # Sums for count-type features
    for sum_key in ("hr_spikes", "hr_bradycard", "active_epochs", "spikes_count"):
        if sum_key in window_feature_list[0]:
            aggregated[sum_key] = float(sum(w.get(sum_key, 0) for w in window_feature_list))

    return aggregated


def compute_summary_stats(values: Sequence[float]) -> Dict[str, float]:
    """Compute a standard statistical summary for a 1-D numeric sequence.

    Returns a dict with keys: mean, std, min, max, range, median, q25, q75, iqr,
    diff_mean, diff_std, zero_crossings.
    """
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 0:
        return {k: 0.0 for k in ("mean", "std", "min", "max", "range",
                                  "median", "q25", "q75", "iqr",
                                  "diff_mean", "diff_std", "zero_crossings")}
    diff = np.diff(arr)
    return {
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "range": float(np.max(arr) - np.min(arr)),
        "median": float(np.median(arr)),
        "q25": float(np.percentile(arr, 25)),
        "q75": float(np.percentile(arr, 75)),
        "iqr": float(np.percentile(arr, 75) - np.percentile(arr, 25)),
        "diff_mean": float(np.mean(diff)) if len(diff) else 0.0,
        "diff_std": float(np.std(diff, ddof=1)) if len(diff) > 1 else 0.0,
        "zero_crossings": float(np.sum(np.diff(np.sign(arr)) != 0)) if len(arr) > 1 else 0.0,
    }

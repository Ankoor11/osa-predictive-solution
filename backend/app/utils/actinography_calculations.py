"""
Actinography Calculation Utilities
====================================
Pure vectorised functions for movement / activity analysis from 3-axis
accelerometer data.  Used by ActinographyProcessor.

OSA-specific metrics (jerk, arousal count, immobility, postural changes) are
designed to correlate with sleep disturbance patterns observed in OSA patients.

References
----------
* Ancoli-Israel et al. – The Role of Actigraphy in the Study of Sleep (2003)
* IEEE Standard for Wearable Cuffless Blood Pressure Measuring Devices
"""

from __future__ import annotations

import logging
from typing import Dict, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)


# ─── Gravity Removal & Magnitude ────────────────────────────────────────────────

def compute_magnitude(
    ax: np.ndarray,
    ay: np.ndarray,
    az: np.ndarray,
    *,
    gravity_g: float = 1.0,
    high_pass_filtered: bool = True,
) -> np.ndarray:
    """Compute vector magnitude of 3-axis accelerometer data.

    When ``high_pass_filtered=True``, the gravity component is assumed already
    removed by a high-pass filter.  Otherwise subtract ``gravity_g`` from the
    mean of each axis.

    Returns magnitude in the same units as the input (g or m/s²).
    """
    ax = np.asarray(ax, dtype=np.float64)
    ay = np.asarray(ay, dtype=np.float64)
    az = np.asarray(az, dtype=np.float64)

    if not high_pass_filtered:
        ax = ax - np.mean(ax)
        ay = ay - np.mean(ay)
        az = az - np.mean(az)

    return np.sqrt(ax ** 2 + ay ** 2 + az ** 2)


# ─── Activity Detection ─────────────────────────────────────────────────────────

def classify_activity_level(
    mean_mag: float,
    movement_pct: float,
    *,
    sedentary_mag: float = 0.05,
    light_mag: float = 0.20,
    moderate_mag: float = 0.50,
    sedentary_pct: float = 10.0,
    light_pct: float = 30.0,
    moderate_pct: float = 70.0,
) -> str:
    """Classify a window into one of four activity levels.

    Classification is based on mean acceleration magnitude and the percentage
    of the window that shows movement above threshold.

    Returns
    -------
    One of ``"SEDENTARY"``, ``"LIGHT_MOVEMENT"``, ``"MODERATE_MOVEMENT"``,
    ``"VIGOROUS_MOVEMENT"``.
    """
    if mean_mag < sedentary_mag and movement_pct < sedentary_pct:
        return "SEDENTARY"
    if mean_mag < light_mag and movement_pct < light_pct:
        return "LIGHT_MOVEMENT"
    if mean_mag < moderate_mag and movement_pct < moderate_pct:
        return "MODERATE_MOVEMENT"
    return "VIGOROUS_MOVEMENT"


# ─── Movement Metrics ───────────────────────────────────────────────────────────

def compute_activity_count(magnitude: np.ndarray, fs: float) -> float:
    """Activity count = integral (AUC) of magnitude over the window.

    Standard actigraphy activity count approximation.
    """
    magnitude = np.asarray(magnitude, dtype=np.float64)
    dt = 1.0 / fs
    return float(np.trapz(magnitude, dx=dt))


def compute_jerk(
    magnitude: np.ndarray,
    fs: float,
) -> float:
    """Jerk = rate of acceleration change (smoothness indicator).

    High jerk → sudden, abrupt movements (potential arousal / apnea event).
    Returned as the mean absolute jerk value.
    """
    magnitude = np.asarray(magnitude, dtype=np.float64)
    if len(magnitude) < 2:
        return 0.0
    jerk = np.abs(np.diff(magnitude) * fs)   # d(accel)/dt
    return float(np.mean(jerk))


def compute_movement_metrics(
    magnitude: np.ndarray,
    fs: float,
    threshold_g: float = 0.05,
) -> Dict[str, float]:
    """Return movement metrics dict for one window of magnitude data.

    Parameters
    ----------
    magnitude: 1-D acceleration magnitude array.
    fs: Sampling frequency (Hz).
    threshold_g: Movement detection threshold (g or m/s²).
    """
    magnitude = np.asarray(magnitude, dtype=np.float64)
    n = len(magnitude)
    dt = 1.0 / fs

    movement_flag = magnitude > threshold_g
    movement_samples = int(movement_flag.sum())
    movement_duration_sec = movement_samples * dt
    movement_duration_pct = 100.0 * movement_samples / n if n > 0 else 0.0

    mean_mag = float(np.mean(magnitude))
    peak_mag = float(np.max(magnitude)) if n > 0 else 0.0
    mag_std = float(np.std(magnitude, ddof=1)) if n > 1 else 0.0
    activity_count = compute_activity_count(magnitude, fs)
    jerk = compute_jerk(magnitude, fs)

    # Count distinct activity bouts (consecutive movement blocks)
    transitions = np.diff(movement_flag.astype(int))
    activity_bouts = int(np.sum(transitions == 1))  # rising edges
    # Fragmentation index = total rest→activity + activity→rest transitions
    fragmentation_index = int(np.sum(np.abs(transitions)))

    # Longest rest period (samples → seconds)
    rest_flag = ~movement_flag
    if rest_flag.any():
        rest_lengths = _run_lengths(rest_flag)
        rest_period_duration = float(max(rest_lengths) * dt)
    else:
        rest_period_duration = 0.0

    return {
        "total_activity_count": activity_count,
        "mean_acceleration": mean_mag,
        "peak_acceleration": peak_mag,
        "acceleration_variability": mag_std,
        "movement_duration_sec": movement_duration_sec,
        "movement_duration_percent": movement_duration_pct,
        "rest_period_duration": rest_period_duration,
        "activity_bouts": float(activity_bouts),
        "fragmentation_index": float(fragmentation_index),
        "jerk_index": jerk,
    }


def _run_lengths(flag: np.ndarray) -> list:
    """Return lengths of consecutive True runs in a boolean array."""
    lengths = []
    count = 0
    for val in flag:
        if val:
            count += 1
        elif count > 0:
            lengths.append(count)
            count = 0
    if count > 0:
        lengths.append(count)
    return lengths if lengths else [0]


# ─── Axis Dominance ─────────────────────────────────────────────────────────────

def compute_axis_dominance(
    ax: np.ndarray,
    ay: np.ndarray,
    az: np.ndarray,
) -> Dict[str, float]:
    """Compute per-axis contribution to total motion (posture indicator).

    Returns x_dominance, y_dominance, z_dominance each in [0, 1] that sum to 1.
    """
    ax = np.asarray(ax, dtype=np.float64)
    ay = np.asarray(ay, dtype=np.float64)
    az = np.asarray(az, dtype=np.float64)

    x_mean = float(np.mean(np.abs(ax)))
    y_mean = float(np.mean(np.abs(ay)))
    z_mean = float(np.mean(np.abs(az)))
    total = x_mean + y_mean + z_mean + 1e-9

    return {
        "x_dominance": x_mean / total,
        "y_dominance": y_mean / total,
        "z_dominance": z_mean / total,
    }


# ─── Sleep-Specific Metrics ─────────────────────────────────────────────────────

def compute_sleep_metrics(
    magnitude: np.ndarray,
    ax: np.ndarray,
    ay: np.ndarray,
    az: np.ndarray,
    fs: float,
    *,
    immobility_threshold_g: float = 0.05,
    arousal_threshold_sd: float = 2.0,
) -> Dict[str, float]:
    """Compute OSA-relevant sleep actinography metrics for a window.

    Parameters
    ----------
    magnitude: Pre-computed acceleration magnitude.
    ax, ay, az: Raw axis data (for postural change detection).
    fs: Sampling frequency.
    immobility_threshold_g: Threshold below which sample is considered still.
    arousal_threshold_sd: Multiples of std above mean to flag movement arousal.
    """
    magnitude = np.asarray(magnitude, dtype=np.float64)

    # Immobility index – % of time with magnitude below threshold
    n = len(magnitude)
    immobility_samples = int(np.sum(magnitude < immobility_threshold_g))
    immobility_index = float(immobility_samples / n) if n > 0 else 0.0

    # Movement arousal count – peaks significantly above mean
    mean_mag = np.mean(magnitude)
    std_mag = np.std(magnitude, ddof=1) if len(magnitude) > 1 else 1e-9
    arousal_threshold = mean_mag + arousal_threshold_sd * std_mag
    arousal_count = int(np.sum(magnitude > arousal_threshold))

    # Postural change frequency – count of dominant-axis switches
    postural_change_frequency = _count_postural_changes(ax, ay, az, fs)

    return {
        "immobility_index": immobility_index,
        "movement_arousal_count": float(arousal_count),
        "postural_change_frequency": float(postural_change_frequency),
    }


def _count_postural_changes(
    ax: np.ndarray,
    ay: np.ndarray,
    az: np.ndarray,
    fs: float,
    min_duration_sec: float = 2.0,
) -> int:
    """Count how often the dominant axis switches (proxy for position change).

    Only counts transitions maintained for at least ``min_duration_sec``
    to avoid counting transient bumps.
    """
    ax = np.asarray(ax, dtype=np.float64)
    ay = np.asarray(ay, dtype=np.float64)
    az = np.asarray(az, dtype=np.float64)

    # Dominant axis at each sample: 0=X, 1=Y, 2=Z
    stacked = np.stack([np.abs(ax), np.abs(ay), np.abs(az)], axis=1)
    dominant = np.argmax(stacked, axis=1)

    # Smooth out short fluctuations
    min_samples = max(1, int(min_duration_sec * fs))
    changes = 0
    current = dominant[0]
    run = 1
    for i in range(1, len(dominant)):
        if dominant[i] == current:
            run += 1
        else:
            if run >= min_samples:
                changes += 1
                current = dominant[i]
            run = 1

    return changes

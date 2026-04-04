"""
Signal Processing Utilities
============================
Pure, dependency-agnostic functions used by both the HRV and Actinography
processors.  All functions are vectorised with NumPy for performance.
"""

from __future__ import annotations

import logging
from typing import Optional, Tuple

import numpy as np
from scipy import signal, interpolate

logger = logging.getLogger(__name__)


# ─── Normalisation ──────────────────────────────────────────────────────────────

def normalize_signal(x: np.ndarray, method: str = "minmax") -> np.ndarray:
    """Normalise a 1-D signal.

    Parameters
    ----------
    x: Input signal array.
    method: ``"minmax"``  → [0, 1]  |  ``"zscore"`` → zero-mean, unit-std.

    Returns
    -------
    Normalised array (same dtype as input).
    """
    x = np.asarray(x, dtype=np.float64)
    if method == "minmax":
        xmin, xmax = x.min(), x.max()
        if xmax - xmin < 1e-9:
            return np.zeros_like(x)
        return (x - xmin) / (xmax - xmin)
    elif method == "zscore":
        std = x.std(ddof=1)
        if std < 1e-9:
            return np.zeros_like(x)
        return (x - x.mean()) / std
    else:
        raise ValueError(f"Unknown normalisation method: '{method}'")


# ─── Detrending ─────────────────────────────────────────────────────────────────

def detrend_signal(x: np.ndarray, degree: int = 3) -> np.ndarray:
    """Remove polynomial baseline drift from signal *x*.

    Parameters
    ----------
    x: 1-D signal.
    degree: Polynomial degree (3–5 recommended for PPG).
    """
    x = np.asarray(x, dtype=np.float64)
    t = np.arange(len(x))
    coeffs = np.polyfit(t, x, deg=degree)
    trend = np.polyval(coeffs, t)
    return x - trend


# ─── Butterworth Filter ─────────────────────────────────────────────────────────

def butterworth_filter(
    x: np.ndarray,
    fs: float,
    lowcut: Optional[float] = None,
    highcut: Optional[float] = None,
    order: int = 4,
) -> np.ndarray:
    """Apply a zero-phase Butterworth filter (forward + backward pass).

    Parameters
    ----------
    x: 1-D signal.
    fs: Sampling frequency (Hz).
    lowcut: Low-pass cut-off (Hz).  Set to ``None`` for high-pass only.
    highcut: High-pass cut-off (Hz).  Set to ``None`` for low-pass only.
    order: Filter order *per direction* (total = 2×order after sosfiltfilt).

    Returns
    -------
    Filtered signal.
    """
    nyq = fs / 2.0
    x = np.asarray(x, dtype=np.float64)

    if lowcut is not None and highcut is not None:
        btype = "bandpass"
        Wn = [lowcut / nyq, highcut / nyq]
    elif lowcut is not None:
        btype = "highpass"
        Wn = lowcut / nyq
    elif highcut is not None:
        btype = "lowpass"
        Wn = highcut / nyq
    else:
        raise ValueError("At least one of lowcut / highcut must be specified.")

    Wn_arr = np.clip(Wn if isinstance(Wn, list) else [Wn], 1e-4, 1 - 1e-4)
    Wn_final = Wn_arr.tolist() if len(Wn_arr) > 1 else float(Wn_arr[0])

    sos = signal.butter(order, Wn_final, btype=btype, output="sos")
    y = signal.sosfiltfilt(sos, x)
    return y


# ─── Moving-Average Smoother ────────────────────────────────────────────────────

def moving_average(x: np.ndarray, window: int = 5) -> np.ndarray:
    """Apply a causal moving-average filter with edge replication padding."""
    x = np.asarray(x, dtype=np.float64)
    window = max(1, window)
    padded = np.pad(x, (window // 2, window - 1 - window // 2), mode="edge")
    return np.convolve(padded, np.ones(window) / window, mode="valid")


# ─── NaN / Outlier Interpolation ────────────────────────────────────────────────

def interpolate_nans(x: np.ndarray) -> np.ndarray:
    """Replace NaN values in *x* using cubic-spline interpolation.

    Leading or trailing NaNs are filled with the nearest valid value.
    """
    x = np.asarray(x, dtype=np.float64)
    nans = np.isnan(x)
    if not nans.any():
        return x
    valid_idx = np.where(~nans)[0]
    if len(valid_idx) < 2:
        return np.where(nans, 0.0, x)
    f = interpolate.interp1d(
        valid_idx, x[valid_idx], kind="cubic", bounds_error=False,
        fill_value=(x[valid_idx[0]], x[valid_idx[-1]])
    )
    x[nans] = f(np.where(nans)[0])
    return x


# ─── Resampling ─────────────────────────────────────────────────────────────────

def resample_timeseries(
    timestamps_ms: np.ndarray,
    values: np.ndarray,
    target_fs_hz: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Resample an irregularly-sampled signal to a uniform grid.

    Parameters
    ----------
    timestamps_ms: Timestamps in milliseconds.
    values: Signal values corresponding to each timestamp.
    target_fs_hz: Target sampling frequency in Hz.

    Returns
    -------
    (uniform_timestamps_ms, resampled_values)
    """
    timestamps_ms = np.asarray(timestamps_ms, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)

    step_ms = 1000.0 / target_fs_hz
    t_uniform = np.arange(timestamps_ms[0], timestamps_ms[-1], step_ms)

    f = interpolate.interp1d(
        timestamps_ms, values, kind="linear",
        bounds_error=False, fill_value="extrapolate"
    )
    return t_uniform, f(t_uniform)


# ─── Signal Quality Score (SNR) ─────────────────────────────────────────────────

def compute_snr(x: np.ndarray, peaks: np.ndarray) -> float:
    """Estimate PPG Signal-to-Noise Ratio from peak heights vs. noise floor.

    Returns a [0, 1] quality score.
    """
    if len(peaks) < 2:
        return 0.0
    x = np.asarray(x, dtype=np.float64)
    peak_heights = x[peaks]
    noise_std = np.std(x) + 1e-9
    snr_linear = (np.mean(peak_heights) - np.mean(x)) / noise_std
    # Map to [0, 1] using a sigmoid-like clamp
    return float(np.clip(snr_linear / 10.0, 0.0, 1.0))

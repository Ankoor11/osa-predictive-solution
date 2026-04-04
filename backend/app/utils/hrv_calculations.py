"""
HRV (Heart Rate Variability) Calculation Utilities
====================================================
All functions are pure (no side-effects) and vectorised with NumPy.
They operate on sanitised RR-interval arrays (milliseconds) and return
scalar or dict results that the HRVProcessor assembles into feature rows.

References
----------
* Task Force of ESC/NASPE (1996) – HRV standards of measurement
* Malik et al. (1996) – HRV: Physiological Interpretation and Clinical Use
"""

from __future__ import annotations

import logging
import math
from typing import Dict, Optional, Tuple

import numpy as np
from scipy import signal as sp_signal
from scipy import interpolate

logger = logging.getLogger(__name__)


# ─── Time-Domain Metrics ────────────────────────────────────────────────────────

def compute_sdnn(rr_ms: np.ndarray) -> float:
    """Standard Deviation of NN Intervals (ms)."""
    rr_ms = np.asarray(rr_ms, dtype=np.float64)
    if len(rr_ms) < 2:
        return 0.0
    return float(np.std(rr_ms, ddof=1))


def compute_rmssd(rr_ms: np.ndarray) -> float:
    """Root Mean Square of Successive RR Differences (ms).

    Formula: sqrt( sum((RR[i+1] - RR[i])^2) / (n-1) )
    Reflects parasympathetic (vagal) activity.
    """
    rr_ms = np.asarray(rr_ms, dtype=np.float64)
    if len(rr_ms) < 2:
        return 0.0
    diffs = np.diff(rr_ms)
    return float(np.sqrt(np.mean(diffs ** 2)))


def compute_pnn50(rr_ms: np.ndarray) -> float:
    """Percentage of successive RR-interval differences > 50 ms (0–100 %)."""
    rr_ms = np.asarray(rr_ms, dtype=np.float64)
    if len(rr_ms) < 2:
        return 0.0
    diffs = np.abs(np.diff(rr_ms))
    return float(np.sum(diffs > 50) / len(diffs) * 100.0)


def compute_mean_hr(rr_ms: np.ndarray) -> float:
    """Mean heart rate (bpm) from RR intervals."""
    rr_ms = np.asarray(rr_ms, dtype=np.float64)
    if len(rr_ms) == 0 or np.mean(rr_ms) < 1e-6:
        return 0.0
    return float(60_000.0 / np.mean(rr_ms))


def compute_hr_variability(rr_ms: np.ndarray) -> float:
    """Standard deviation of instantaneous heart rate (bpm)."""
    rr_ms = np.asarray(rr_ms, dtype=np.float64)
    if len(rr_ms) < 2:
        return 0.0
    hr = 60_000.0 / rr_ms
    return float(np.std(hr, ddof=1))


def compute_time_domain(rr_ms: np.ndarray) -> Dict[str, float]:
    """Return all time-domain HRV metrics as a single dict."""
    return {
        "sdnn": compute_sdnn(rr_ms),
        "rmssd": compute_rmssd(rr_ms),
        "pnn50": compute_pnn50(rr_ms),
        "heart_rate_mean": compute_mean_hr(rr_ms),
        "heart_rate_std": compute_hr_variability(rr_ms),
        "rr_interval_mean": float(np.mean(rr_ms)) if len(rr_ms) else 0.0,
        "rr_interval_std": float(np.std(rr_ms, ddof=1)) if len(rr_ms) > 1 else 0.0,
    }


# ─── Frequency-Domain Metrics ───────────────────────────────────────────────────

def compute_frequency_domain(
    rr_ms: np.ndarray,
    timestamps_ms: Optional[np.ndarray] = None,
    fs_interp_hz: float = 4.0,
) -> Dict[str, float]:
    """Compute VLF / LF / HF power spectral bands via Welch's method.

    The RR intervals are first resampled to a uniform grid before FFT.

    Parameters
    ----------
    rr_ms: RR interval series (ms).
    timestamps_ms: Beat timestamps (ms).  If None, beats are assumed equally-
        spaced at the mean RR.
    fs_interp_hz: Resampling frequency (Hz) for the interpolated tachogram.
    """
    rr = np.asarray(rr_ms, dtype=np.float64)
    n = len(rr)
    if n < 20:
        return {k: 0.0 for k in ("vlf_power", "lf_power", "hf_power",
                                   "lf_hf_ratio", "total_power")}

    # Build timestamps if not provided
    if timestamps_ms is None:
        t_beats = np.cumsum(np.concatenate([[0], rr[:-1]]))
    else:
        t_beats = np.asarray(timestamps_ms, dtype=np.float64)[:n] - timestamps_ms[0]

    # Resample to uniform grid (cubic spline)
    t_uniform = np.arange(t_beats[0], t_beats[-1], 1000.0 / fs_interp_hz)
    if len(t_uniform) < 10:
        return {k: 0.0 for k in ("vlf_power", "lf_power", "hf_power",
                                   "lf_hf_ratio", "total_power")}

    f_interp = interpolate.interp1d(
        t_beats, rr, kind="cubic", bounds_error=False,
        fill_value=(rr[0], rr[-1])
    )
    rr_uniform = f_interp(t_uniform)

    # Welch PSD
    nperseg = min(256, len(rr_uniform))
    freqs, psd = sp_signal.welch(
        rr_uniform, fs=fs_interp_hz, nperseg=nperseg, scaling="density"
    )
    delta_f = freqs[1] - freqs[0] if len(freqs) > 1 else 1.0

    # Frequency band power (trapezoidal integration)
    def _band_power(flo: float, fhi: float) -> float:
        mask = (freqs >= flo) & (freqs < fhi)
        return float(np.trapz(psd[mask], freqs[mask])) if mask.any() else 0.0

    vlf = _band_power(0.0033, 0.04)
    lf  = _band_power(0.04, 0.15)
    hf  = _band_power(0.15, 0.40)
    total = vlf + lf + hf
    lf_hf = (lf / hf) if hf > 1e-9 else 0.0

    return {
        "vlf_power": vlf,
        "lf_power": lf,
        "hf_power": hf,
        "lf_hf_ratio": lf_hf,
        "total_power": total,
    }


# ─── Non-Linear Metrics ─────────────────────────────────────────────────────────

def compute_sample_entropy(rr_ms: np.ndarray, m: int = 2, r: float = 0.2) -> float:
    """Compute Sample Entropy (SampEn) of RR series.

    Uses a vectorised template-matching approach without storing all templates.

    Parameters
    ----------
    m: Template length (typically 2).
    r: Tolerance band as fraction of signal std.
    """
    rr = np.asarray(rr_ms, dtype=np.float64)
    n = len(rr)
    if n < 4 * m:
        return 0.0

    std = np.std(rr, ddof=1)
    if std < 1e-9:
        return 0.0
    r_abs = r * std

    def _count_templates(m_len: int) -> int:
        count = 0
        for i in range(n - m_len):
            template = rr[i : i + m_len]
            # Chebyshev (inf-norm) distance to all other templates
            for j in range(n - m_len):
                if i != j:
                    if np.max(np.abs(rr[j : j + m_len] - template)) <= r_abs:
                        count += 1
        return count

    try:
        A = _count_templates(m + 1)
        B = _count_templates(m)
        if B == 0:
            return 0.0
        sampen = -math.log(A / B)
        return float(np.clip(sampen, 0.0, 10.0))
    except Exception as e:
        logger.debug("Sample entropy computation failed: %s", e)
        return 0.0


def compute_dfa(rr_ms: np.ndarray) -> Dict[str, float]:
    """Detrended Fluctuation Analysis (DFA) – α1 and α2 exponents.

    α1 short-range correlations: scales 4–16 beats.
    α2 long-range correlations:  scales 16–64 beats.

    Returns dict with keys ``dfa_alpha1``, ``dfa_alpha2``.
    """
    rr = np.asarray(rr_ms, dtype=np.float64)
    n = len(rr)
    if n < 64:
        return {"dfa_alpha1": 1.0, "dfa_alpha2": 1.0}

    # Integrate series
    y = np.cumsum(rr - rr.mean())

    def _rms_at_scale(s: int) -> float:
        """RMS of the detrended profile at box size s."""
        n_boxes = n // s
        if n_boxes == 0:
            return 0.0
        f2_list = []
        for k in range(n_boxes):
            seg = y[k * s : (k + 1) * s]
            t = np.arange(s)
            c = np.polyfit(t, seg, deg=1)
            seg_trend = np.polyval(c, t)
            f2_list.append(np.mean((seg - seg_trend) ** 2))
        return float(np.sqrt(np.mean(f2_list)))

    def _alpha(scales: list) -> float:
        rms_vals = [_rms_at_scale(s) for s in scales]
        valid = [(s, r) for s, r in zip(scales, rms_vals) if r > 1e-9]
        if len(valid) < 2:
            return 1.0
        log_s = np.log(np.array([v[0] for v in valid]))
        log_r = np.log(np.array([v[1] for v in valid]))
        slope, _ = np.polyfit(log_s, log_r, deg=1)
        return float(np.clip(slope, -1.0, 3.0))

    alpha1_scales = list(range(4, 17))
    alpha2_scales = list(range(16, min(65, n // 2)))

    return {
        "dfa_alpha1": _alpha(alpha1_scales),
        "dfa_alpha2": _alpha(alpha2_scales) if len(alpha2_scales) > 1 else 1.0,
    }


def compute_nonlinear_metrics(rr_ms: np.ndarray) -> Dict[str, float]:
    """Return all non-linear HRV metrics as a single dict."""
    return {
        "sample_entropy": compute_sample_entropy(rr_ms),
        **compute_dfa(rr_ms),
    }

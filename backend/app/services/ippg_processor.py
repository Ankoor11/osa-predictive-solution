"""
IPPG (Imaging Photoplethysmography) Processor
===============================================
Production-grade signal processing pipeline for camera-based heart rate
monitoring on mobile devices.

Architecture
------------
* ``IPPGSignalBuffer`` — thread-safe sliding window (8–12 s) storing
  timestamps and green-channel intensities.
* ``IPPGProcessor`` — stateless 10-stage pipeline that takes a buffer
  snapshot and returns a structured JSON result.

Pipeline stages
---------------
1.  ROI extraction & green-channel averaging
2.  Finger / tissue-presence validation
3.  Motion artifact rejection
4.  Detrending + bandpass filtering (0.7 – 3.5 Hz)
5.  Signal Quality Index (SQI) via spectral purity
6.  Peak detection with adaptive prominence
7.  BPM calculation from RR intervals (with bounds checking)
8.  FFT cross-validation of BPM
9.  Rolling BPM series generation
10. HRV feature extraction (RMSSD, SDNN, pNN50, RR intervals)

All functions are pure / class-methods so the processor is trivially
parallelisable and has no hidden state.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import (
    butter,
    detrend,
    filtfilt,
    find_peaks,
    welch,
)

logger = logging.getLogger(__name__)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Constants & Thresholds
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

DEFAULT_FPS: float = 30.0

# Bandpass filter cutoffs (Hz)
LOW_CUT_HZ: float = 0.7   # 42 BPM
HIGH_CUT_HZ: float = 3.5  # 210 BPM

# Physiological bounds
MIN_BPM: float = 40.0
MAX_BPM: float = 180.0
MIN_PEAK_COUNT: int = 5

# Sliding-window defaults (seconds)
DEFAULT_BUFFER_DURATION_SEC: float = 10.0
MAX_BUFFER_DURATION_SEC: float = 12.0

# Finger-detection thresholds
FINGER_MEAN_INTENSITY_MIN: float = 10.0
FINGER_VARIANCE_MIN: float = 0.1
FINGER_PERIODICITY_THRESHOLD: float = 0.30  # spectral energy ratio

# SQI
SQI_REJECTION_THRESHOLD: float = 0.5

# Motion-artifact detection
MOTION_GRADIENT_THRESHOLD: float = 5.0   # sudden inter-frame jumps
MOTION_PERCENTAGE_LIMIT: float = 0.20    # reject if >20 % frames are artefacts

# FFT cross-validation
FFT_TIGHT_TOLERANCE_BPM: float = 5.0
FFT_LOOSE_TOLERANCE_BPM: float = 15.0

# Rolling BPM window (seconds)
ROLLING_BPM_WINDOW_SEC: float = 4.0


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Sliding-Window Signal Buffer
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class IPPGSignalBuffer:
    """Thread-safe sliding-window buffer for real-time IPPG frame data.

    The buffer retains the most recent *max_duration_sec* seconds of data
    and automatically evicts older samples on each ``push``.

    Attributes
    ----------
    max_duration_sec : float
        Maximum window size in seconds.
    """

    def __init__(self, max_duration_sec: float = MAX_BUFFER_DURATION_SEC) -> None:
        self.max_duration_sec = max_duration_sec
        self._timestamps: Deque[float] = deque()
        self._raw_signal: Deque[float] = deque()
        self._lock = threading.Lock()

    # ── Write ──

    def push(self, timestamp: float, green_intensity: float) -> None:
        """Append a single frame sample and evict stale entries."""
        with self._lock:
            self._timestamps.append(timestamp)
            self._raw_signal.append(green_intensity)
            self._evict()

    def push_batch(self, timestamps: List[float], intensities: List[float]) -> None:
        """Append multiple samples at once."""
        with self._lock:
            self._timestamps.extend(timestamps)
            self._raw_signal.extend(intensities)
            self._evict()

    # ── Read ──

    def snapshot(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return a copy of the current buffer as NumPy arrays.

        Returns
        -------
        (timestamps, raw_signal) — both 1-D float64 arrays.
        """
        with self._lock:
            return (
                np.array(self._timestamps, dtype=np.float64),
                np.array(self._raw_signal, dtype=np.float64),
            )

    @property
    def duration_sec(self) -> float:
        with self._lock:
            if len(self._timestamps) < 2:
                return 0.0
            return self._timestamps[-1] - self._timestamps[0]

    @property
    def length(self) -> int:
        with self._lock:
            return len(self._timestamps)

    def clear(self) -> None:
        with self._lock:
            self._timestamps.clear()
            self._raw_signal.clear()

    # ── Internal ──

    def _evict(self) -> None:
        """Remove samples older than *max_duration_sec* from the front."""
        if len(self._timestamps) < 2:
            return
        cutoff = self._timestamps[-1] - self.max_duration_sec
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()
            self._raw_signal.popleft()


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Core Processing Pipeline
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class IPPGProcessor:
    """Robust, production-grade IPPG heart-rate processing pipeline.

    Every public method is either ``@staticmethod`` or ``@classmethod``
    so the processor carries no mutable state between calls.
    """

    # ── Stage 1: ROI Extraction ──────────────────────────────────────────────

    @staticmethod
    def extract_roi(
        frames: np.ndarray,
        roi_fraction: float = 0.25,
    ) -> np.ndarray:
        """Extract centre ROI and compute per-frame mean green intensity.

        Parameters
        ----------
        frames : np.ndarray
            Shape ``(N, H, W, C)`` where C ≥ 3 (RGB).
        roi_fraction : float
            Fraction of the frame to use as the centre ROI (0–1).

        Returns
        -------
        1-D array of length N — mean green intensity per frame.
        """
        if frames.ndim != 4:
            raise ValueError(f"Expected 4-D array (N, H, W, C), got {frames.ndim}-D")
        _, h, w, c = frames.shape
        if c < 3:
            raise ValueError(f"Expected ≥3 channels (RGB), got {c}")

        margin = (1.0 - roi_fraction) / 2.0
        h_s, h_e = int(h * margin), int(h * (1.0 - margin))
        w_s, w_e = int(w * margin), int(w * (1.0 - margin))

        roi_green = frames[:, h_s:h_e, w_s:w_e, 1]  # Green channel
        return np.mean(roi_green, axis=(1, 2))

    # ── Stage 2: Finger / Tissue Validation ──────────────────────────────────

    @staticmethod
    def validate_finger(
        signal: np.ndarray,
        fs: float = DEFAULT_FPS,
        *,
        mean_threshold: float = FINGER_MEAN_INTENSITY_MIN,
        variance_threshold: float = FINGER_VARIANCE_MIN,
        periodicity_threshold: float = FINGER_PERIODICITY_THRESHOLD,
    ) -> str:
        """Determine whether a finger is placed over the camera.

        Checks performed (in order):
        1. Mean intensity — too low means camera is uncovered.
        2. Variance — near-zero means flat / no pulsatile signal.
        3. Periodicity — spectral energy in HR band must exceed threshold.

        Returns
        -------
        ``"valid"`` | ``"NO_FINGER"`` | ``"INVALID_SIGNAL"``
        """
        if len(signal) == 0:
            return "NO_FINGER"

        mean_i = float(np.mean(signal))
        var_i = float(np.var(signal))

        # Check 1: brightness
        if mean_i < mean_threshold:
            return "NO_FINGER"

        # Check 2: variance
        if var_i < variance_threshold:
            return "INVALID_SIGNAL"

        # Check 3: periodicity — is there spectral energy in the HR band?
        if len(signal) >= int(fs * 2):
            try:
                freqs, psd = welch(signal, fs, nperseg=min(int(fs * 4), len(signal)))
                hr_mask = (freqs >= LOW_CUT_HZ) & (freqs <= HIGH_CUT_HZ)
                total_power = float(np.sum(psd))
                if total_power > 0:
                    hr_ratio = float(np.sum(psd[hr_mask])) / total_power
                    if hr_ratio < periodicity_threshold:
                        return "INVALID_SIGNAL"
            except Exception:
                pass  # Fail open — other checks already passed

        return "valid"

    # ── Stage 3: Motion Artifact Detection ───────────────────────────────────

    @staticmethod
    def detect_motion_artifacts(
        signal: np.ndarray,
        gradient_threshold: float = MOTION_GRADIENT_THRESHOLD,
        max_artifact_pct: float = MOTION_PERCENTAGE_LIMIT,
    ) -> Tuple[bool, float, np.ndarray]:
        """Detect sudden inter-frame jumps indicative of motion artefacts.

        Returns
        -------
        (is_clean, artifact_ratio, artifact_mask)
        """
        if len(signal) < 3:
            return True, 0.0, np.zeros(len(signal), dtype=bool)

        gradients = np.abs(np.diff(signal))
        median_grad = np.median(gradients)
        mad_grad = np.median(np.abs(gradients - median_grad))
        threshold = median_grad + gradient_threshold * max(mad_grad, 1e-6)

        artifact_mask = np.zeros(len(signal), dtype=bool)
        artifact_indices = np.where(gradients > threshold)[0]
        for idx in artifact_indices:
            # Mark the affected sample and its immediate neighbours
            lo = max(0, idx)
            hi = min(len(signal), idx + 2)
            artifact_mask[lo:hi] = True

        ratio = float(np.sum(artifact_mask)) / len(signal)
        is_clean = ratio <= max_artifact_pct
        return is_clean, ratio, artifact_mask

    # ── Stage 4: Preprocessing (Detrend + Bandpass + Normalise) ──────────────

    @staticmethod
    def preprocess_signal(
        signal: np.ndarray,
        fs: float = DEFAULT_FPS,
        *,
        low_cut: float = LOW_CUT_HZ,
        high_cut: float = HIGH_CUT_HZ,
        filter_order: int = 4,
        artifact_mask: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Detrend → (optionally interpolate artefacts) → bandpass → normalise.

        Parameters
        ----------
        signal : np.ndarray
            Raw green-channel intensity time series.
        fs : float
            Sampling frequency (Hz).
        artifact_mask : np.ndarray | None
            Boolean mask from ``detect_motion_artifacts``. Marked positions
            are replaced with cubic-spline interpolation before filtering.

        Returns
        -------
        Filtered, zero-mean, unit-variance signal.
        """
        x = np.asarray(signal, dtype=np.float64).copy()

        if len(x) < 15:
            return x

        # Interpolate over motion artefacts
        if artifact_mask is not None and np.any(artifact_mask):
            valid = ~artifact_mask
            if np.sum(valid) >= 4:
                from scipy.interpolate import interp1d
                indices = np.arange(len(x))
                f = interp1d(
                    indices[valid], x[valid], kind="cubic",
                    bounds_error=False, fill_value="extrapolate",
                )
                x[artifact_mask] = f(indices[artifact_mask])

        # Step 1: Detrend (remove low-frequency baseline drift)
        x = detrend(x)

        # Step 2: Bandpass filter
        nyq = 0.5 * fs
        low = low_cut / nyq
        high = high_cut / nyq

        # Ensure Nyquist constraints
        low = max(low, 1e-4)
        high = min(high, 1.0 - 1e-4)

        # scipy filtfilt needs at least 3 × padlen samples
        padlen_default = 3 * (3 * filter_order + 1)
        if len(x) <= padlen_default:
            # Fall back to lower order or skip
            filter_order = max(1, (len(x) // 9) - 1)
            if filter_order < 1:
                return _z_normalise(x)

        b, a = butter(filter_order, [low, high], btype="band")
        x = filtfilt(b, a, x)

        # Step 3: Z-score normalise
        return _z_normalise(x)

    # ── Stage 5: Signal Quality Index (SQI) ──────────────────────────────────

    @staticmethod
    def compute_sqi(
        filtered_signal: np.ndarray,
        fs: float = DEFAULT_FPS,
        peaks: Optional[np.ndarray] = None,
    ) -> float:
        """Compute a composite Signal Quality Index ∈ [0, 1].

        Components
        ----------
        1. **Spectral purity** — ratio of HR-band power to total power.
        2. **Peak-height consistency** — coefficient of variation of peak amplitudes.
        3. **Peak-interval regularity** — CV of inter-peak distances.

        The three sub-scores are combined as a weighted geometric mean.
        """
        if len(filtered_signal) < int(fs * 2):
            return 0.0

        # — Sub-score 1: spectral purity —
        try:
            freqs, psd = welch(
                filtered_signal, fs,
                nperseg=min(int(fs * 4), len(filtered_signal)),
            )
            hr_mask = (freqs >= LOW_CUT_HZ) & (freqs <= HIGH_CUT_HZ)
            total_power = float(np.sum(psd))
            spectral_purity = float(np.sum(psd[hr_mask])) / total_power if total_power > 0 else 0.0
        except Exception:
            spectral_purity = 0.0

        # — Sub-score 2: peak amplitude consistency —
        peak_consistency = 0.5  # default neutral
        if peaks is not None and len(peaks) >= 3:
            peak_vals = filtered_signal[peaks]
            mean_p = float(np.mean(peak_vals))
            if abs(mean_p) > 1e-9:
                cv = float(np.std(peak_vals)) / abs(mean_p)
                # Lower CV → better quality. Map [0, 1] inversely.
                peak_consistency = float(np.clip(1.0 - cv, 0.0, 1.0))

        # — Sub-score 3: inter-peak regularity —
        interval_regularity = 0.5
        if peaks is not None and len(peaks) >= 4:
            intervals = np.diff(peaks)
            mean_int = float(np.mean(intervals))
            if mean_int > 0:
                cv_int = float(np.std(intervals)) / mean_int
                interval_regularity = float(np.clip(1.0 - cv_int, 0.0, 1.0))

        # Weighted geometric mean (spectral purity dominates)
        sqi = (spectral_purity ** 0.5) * (peak_consistency ** 0.25) * (interval_regularity ** 0.25)
        return float(np.clip(sqi, 0.0, 1.0))

    # ── Stage 6: Peak Detection ──────────────────────────────────────────────

    @staticmethod
    def detect_peaks(
        filtered_signal: np.ndarray,
        fs: float = DEFAULT_FPS,
    ) -> np.ndarray:
        """Detect systolic peaks with adaptive prominence and distance.

        Distance is set to allow up to ``MAX_BPM`` (180 BPM → 0.33 s) while
        prominence adapts to the local signal amplitude to avoid double-
        counting.

        Returns
        -------
        Array of peak indices.
        """
        if len(filtered_signal) < 5:
            return np.array([], dtype=int)

        min_distance = max(2, int(fs * 60.0 / MAX_BPM))
        prominence = float(np.std(filtered_signal)) * 0.5

        peaks, properties = find_peaks(
            filtered_signal,
            distance=min_distance,
            prominence=max(prominence, 0.05),
        )
        return peaks

    # ── Stage 7: BPM Calculation ─────────────────────────────────────────────

    @staticmethod
    def compute_bpm(
        peaks: np.ndarray,
        timestamps: np.ndarray,
    ) -> Tuple[float, np.ndarray, np.ndarray]:
        """Compute mean BPM from RR intervals derived from peak timestamps.

        Returns
        -------
        (bpm, rr_intervals_ms, peak_times)
        * bpm = 0 if constraints are violated.
        * rr_intervals_ms in milliseconds.
        """
        if len(peaks) < MIN_PEAK_COUNT:
            return 0.0, np.array([]), np.array([])

        peak_times = timestamps[peaks]
        rr_intervals = np.diff(peak_times)

        # Auto-detect units: if mean diff < 10 assume seconds, else ms
        mean_diff = float(np.mean(rr_intervals))
        if mean_diff < 10:
            rr_ms = rr_intervals * 1000.0
        else:
            rr_ms = rr_intervals

        rr_sec = rr_ms / 1000.0

        # Remove physiological outliers from RR
        valid_mask = (rr_sec >= 60.0 / MAX_BPM) & (rr_sec <= 60.0 / MIN_BPM)
        rr_sec_clean = rr_sec[valid_mask]
        rr_ms_clean = rr_ms[valid_mask]

        if len(rr_sec_clean) < MIN_PEAK_COUNT - 1:
            return 0.0, rr_ms, peak_times

        bpm = 60.0 / float(np.mean(rr_sec_clean))

        if bpm < MIN_BPM or bpm > MAX_BPM:
            return 0.0, rr_ms_clean, peak_times

        return float(round(bpm, 2)), rr_ms_clean, peak_times

    # ── Stage 8: FFT Cross-Validation ────────────────────────────────────────

    @staticmethod
    def cross_validate_fft(
        filtered_signal: np.ndarray,
        time_domain_bpm: float,
        fs: float = DEFAULT_FPS,
    ) -> Tuple[float, float]:
        """Cross-check time-domain BPM against FFT dominant frequency.

        Returns
        -------
        (fft_bpm, confidence_multiplier)
        """
        if len(filtered_signal) < int(fs * 2) or time_domain_bpm <= 0:
            return 0.0, 0.0

        # Hanning window to reduce spectral leakage
        windowed = filtered_signal * np.hanning(len(filtered_signal))

        fft_vals = np.abs(np.fft.rfft(windowed))
        fft_freqs = np.fft.rfftfreq(len(filtered_signal), 1.0 / fs)

        mask = (fft_freqs >= LOW_CUT_HZ) & (fft_freqs <= HIGH_CUT_HZ)
        if not np.any(mask):
            return 0.0, 0.0

        valid_fft = fft_vals[mask]
        valid_freqs = fft_freqs[mask]

        dominant_freq = valid_freqs[np.argmax(valid_fft)]
        fft_bpm = float(dominant_freq * 60.0)

        diff = abs(fft_bpm - time_domain_bpm)

        if diff < FFT_TIGHT_TOLERANCE_BPM:
            confidence = 1.0
        elif diff < FFT_LOOSE_TOLERANCE_BPM:
            confidence = 0.7
        else:
            confidence = 0.3  # Major disagreement

        return round(fft_bpm, 2), confidence

    # ── Stage 9: Rolling BPM Series ──────────────────────────────────────────

    @staticmethod
    def compute_rolling_bpm(
        peaks: np.ndarray,
        timestamps: np.ndarray,
        window_sec: float = ROLLING_BPM_WINDOW_SEC,
    ) -> List[Dict[str, float]]:
        """Compute a rolling BPM time series over successive windows.

        For each detected peak, a local BPM is estimated from the
        surrounding peaks within ``window_sec``.

        Returns
        -------
        List of ``{"timestamp": float, "bpm": float}`` dicts.
        """
        if len(peaks) < 3:
            return []

        peak_times = timestamps[peaks]
        rr = np.diff(peak_times)

        # Auto-detect units
        mean_rr = float(np.mean(rr))
        if mean_rr > 10:
            rr_sec = rr / 1000.0
        else:
            rr_sec = rr

        series: List[Dict[str, float]] = []
        for i in range(1, len(rr_sec)):
            # Look back up to window_sec
            cumulative = 0.0
            count = 0
            for j in range(i, -1, -1):
                cumulative += rr_sec[j]
                count += 1
                if cumulative >= window_sec:
                    break

            if count >= 2:
                local_bpm = 60.0 / (cumulative / count)
                if MIN_BPM <= local_bpm <= MAX_BPM:
                    series.append({
                        "timestamp": float(peak_times[i + 1]),
                        "bpm": round(local_bpm, 2),
                    })

        return series

    # ── Stage 10: HRV Feature Extraction ─────────────────────────────────────

    @staticmethod
    def extract_hrv(rr_ms: np.ndarray) -> Dict[str, float]:
        """Compute time-domain HRV features from RR intervals (ms).

        Returns
        -------
        Dict with ``rmssd``, ``sdnn``, ``pnn50``, ``mean_rr``, ``rr_count``.
        """
        if len(rr_ms) < 2:
            return {
                "rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0,
                "mean_rr": 0.0, "rr_count": 0,
            }

        diffs = np.diff(rr_ms)

        rmssd = float(np.sqrt(np.mean(diffs ** 2)))
        sdnn = float(np.std(rr_ms, ddof=1))
        pnn50 = float(np.sum(np.abs(diffs) > 50.0) / len(diffs) * 100.0)
        mean_rr = float(np.mean(rr_ms))

        return {
            "rmssd": round(rmssd, 2),
            "sdnn": round(sdnn, 2),
            "pnn50": round(pnn50, 2),
            "mean_rr": round(mean_rr, 2),
            "rr_count": int(len(rr_ms)),
        }

    # ── Main Pipeline Orchestrator ───────────────────────────────────────────

    @classmethod
    def process_buffer(
        cls,
        timestamps: np.ndarray,
        raw_signal: np.ndarray,
        fs: float = DEFAULT_FPS,
    ) -> Dict[str, Any]:
        """Execute the full 10-stage pipeline on a signal buffer.

        This is the primary public API.  It is idempotent — the same
        inputs always produce the same outputs.

        Parameters
        ----------
        timestamps : np.ndarray
            1-D array of frame timestamps (seconds recommended, but
            milliseconds are auto-detected).
        raw_signal : np.ndarray
            1-D array of green-channel mean intensities.
        fs : float
            Approximate frame rate (Hz).

        Returns
        -------
        Structured dict matching the IPPG response schema.
        """
        timestamps = np.asarray(timestamps, dtype=np.float64)
        raw_signal = np.asarray(raw_signal, dtype=np.float64)

        if len(raw_signal) == 0 or len(timestamps) == 0:
            return cls._build_response("INVALID_SIGNAL")

        if len(timestamps) != len(raw_signal):
            return cls._build_response("INVALID_SIGNAL")

        # ── Stage 2: Finger validation ──
        finger_status = cls.validate_finger(raw_signal, fs)
        if finger_status != "valid":
            return cls._build_response(
                finger_status,
                timestamps=timestamps, raw_signal=raw_signal,
            )

        # ── Stage 3: Motion artefact detection ──
        is_clean, artifact_ratio, artifact_mask = cls.detect_motion_artifacts(raw_signal)

        if not is_clean:
            logger.info("Motion artefacts detected (%.1f%%). Attempting interpolation.",
                        artifact_ratio * 100)

        # ── Stage 4: Preprocessing ──
        filtered = cls.preprocess_signal(
            raw_signal, fs, artifact_mask=artifact_mask,
        )

        # ── Stage 6: Peak detection (before SQI so we can include peaks) ──
        peaks = cls.detect_peaks(filtered, fs)

        # ── Stage 5: SQI ──
        sqi = cls.compute_sqi(filtered, fs, peaks=peaks)

        status = "valid"
        if sqi < SQI_REJECTION_THRESHOLD:
            status = "UNRELIABLE"

        # ── Stage 7: BPM ──
        if len(peaks) < MIN_PEAK_COUNT:
            return cls._build_response(
                "INVALID_SIGNAL",
                timestamps=timestamps, raw_signal=raw_signal,
                filtered_signal=filtered, peaks=peaks,
                signal_quality=sqi, artifact_ratio=artifact_ratio,
            )

        bpm, rr_ms, peak_times = cls.compute_bpm(peaks, timestamps)

        if bpm <= 0:
            return cls._build_response(
                "INVALID_SIGNAL",
                timestamps=timestamps, raw_signal=raw_signal,
                filtered_signal=filtered, peaks=peaks,
                signal_quality=sqi, artifact_ratio=artifact_ratio,
            )

        # ── Stage 8: FFT cross-validation ──
        fft_bpm, fft_confidence = cls.cross_validate_fft(filtered, bpm, fs)

        # Composite confidence
        confidence = sqi * fft_confidence
        # Penalise if heavy motion artefacts were detected
        if artifact_ratio > 0.05:
            confidence *= max(0.5, 1.0 - artifact_ratio)

        # ── Stage 9: Rolling BPM ──
        bpm_series = cls.compute_rolling_bpm(peaks, timestamps)

        # ── Stage 10: HRV ──
        hrv = cls.extract_hrv(rr_ms)

        return cls._build_response(
            status,
            bpm=bpm,
            confidence=confidence,
            signal_quality=sqi,
            hrv=hrv,
            timestamps=timestamps,
            raw_signal=raw_signal,
            filtered_signal=filtered,
            peaks=peaks,
            bpm_series=bpm_series,
            fft_bpm=fft_bpm,
            artifact_ratio=artifact_ratio,
            rr_intervals=rr_ms,
        )

    # Backward-compatible alias
    @classmethod
    def process_ippg_buffer(
        cls,
        timestamps: np.ndarray,
        raw_signal: np.ndarray,
        fs: float = DEFAULT_FPS,
    ) -> Dict[str, Any]:
        """Alias for ``process_buffer`` — preserves legacy API."""
        return cls.process_buffer(timestamps, raw_signal, fs)

    # ── Response Builders ────────────────────────────────────────────────────

    @staticmethod
    def _build_response(
        status: str,
        *,
        bpm: float = 0,
        confidence: float = 0.0,
        signal_quality: float = 0.0,
        hrv: Optional[Dict[str, float]] = None,
        timestamps: Optional[np.ndarray] = None,
        raw_signal: Optional[np.ndarray] = None,
        filtered_signal: Optional[np.ndarray] = None,
        peaks: Optional[np.ndarray] = None,
        bpm_series: Optional[List[Dict[str, float]]] = None,
        fft_bpm: float = 0.0,
        artifact_ratio: float = 0.0,
        rr_intervals: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        """Build the canonical response dict."""
        default_hrv = {"rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0, "mean_rr": 0.0, "rr_count": 0}

        return {
            "status": status,
            "bpm": float(round(bpm, 2)) if bpm else 0,
            "confidence": float(round(confidence, 3)),
            "signal_quality": float(round(signal_quality, 3)),
            "fft_bpm": float(round(fft_bpm, 2)),
            "artifact_ratio": float(round(artifact_ratio, 3)),
            "hrv": hrv if hrv is not None else default_hrv,
            "time_series": {
                "timestamps": timestamps.tolist() if timestamps is not None else [],
                "raw_signal": raw_signal.tolist() if raw_signal is not None else [],
                "filtered_signal": filtered_signal.tolist() if filtered_signal is not None else [],
                "peaks": peaks.tolist() if peaks is not None else [],
                "bpm_series": bpm_series if bpm_series is not None else [],
                "rr_intervals_ms": rr_intervals.tolist() if rr_intervals is not None else [],
            },
        }

    # Legacy compatibility shim
    @staticmethod
    def _empty_response(
        status: str,
        timestamps=None,
        raw_signal=None,
        filtered_signal=None,
        peaks=None,
    ) -> Dict[str, Any]:
        """Backward-compatible empty response for legacy callers."""
        return IPPGProcessor._build_response(
            status,
            timestamps=np.asarray(timestamps) if timestamps is not None else None,
            raw_signal=np.asarray(raw_signal) if raw_signal is not None else None,
            filtered_signal=np.asarray(filtered_signal) if filtered_signal is not None else None,
            peaks=np.asarray(peaks) if peaks is not None else None,
        )


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Private Helpers
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _z_normalise(x: np.ndarray) -> np.ndarray:
    """Zero-mean, unit-std normalisation with safe division."""
    std = float(np.std(x))
    if std > 1e-9:
        return (x - np.mean(x)) / std
    return x - np.mean(x)

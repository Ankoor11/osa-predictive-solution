"""
Comprehensive IPPG Processor Tests
====================================
Edge cases covered:
- No finger (dark/uncovered camera)
- Invalid signal (flat / no variance)
- Clean 60 BPM sine wave (golden path)
- Clean 80 BPM sine wave
- Tachycardia simulation (~150 BPM)
- Bradycardia simulation (~45 BPM)
- Noisy signal (random noise, no periodic structure)
- Motion-artifact contaminated signal
- Very short buffer (< 2 seconds)
- Sliding window buffer push / eviction
- ROI extraction from 4-D frame arrays
- HRV extraction sanity checks
- Rolling BPM series generation
- FFT cross-validation agreement / disagreement
"""

import numpy as np
import pytest

from app.services.ippg_processor import (
    DEFAULT_FPS,
    IPPGProcessor,
    IPPGSignalBuffer,
    MAX_BUFFER_DURATION_SEC,
)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Fixtures
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


def _make_ppg(bpm: float, duration_sec: float = 10.0, fs: float = DEFAULT_FPS,
              dc_offset: float = 100.0, amplitude: float = 5.0,
              noise_std: float = 0.1) -> tuple:
    """Generate a synthetic PPG-like sine wave at the given BPM."""
    n = int(fs * duration_sec)
    t = np.linspace(0, duration_sec, n, endpoint=False)
    freq = bpm / 60.0
    heartbeat = amplitude * np.sin(2 * np.pi * freq * t)
    noise = np.random.default_rng(42).normal(0, noise_std, n)
    signal = dc_offset + heartbeat + noise
    return t, signal


@pytest.fixture
def clean_60bpm():
    """Clean 60 BPM (1 Hz) sine wave — the golden path."""
    return _make_ppg(60.0)


@pytest.fixture
def clean_80bpm():
    """Clean 80 BPM (1.33 Hz) sine wave."""
    return _make_ppg(80.0)


@pytest.fixture
def tachycardia_150bpm():
    """Fast heart rate simulation at 150 BPM (2.5 Hz)."""
    return _make_ppg(150.0, amplitude=4.0)


@pytest.fixture
def bradycardia_45bpm():
    """Slow heart rate simulation at 45 BPM (0.75 Hz)."""
    return _make_ppg(45.0, duration_sec=15.0, amplitude=6.0)


@pytest.fixture
def noisy_signal():
    """Random Gaussian noise with no periodic structure at all."""
    rng = np.random.default_rng(99)
    t = np.linspace(0, 10, int(DEFAULT_FPS * 10), endpoint=False)
    signal = 100.0 + rng.normal(0, 15.0, len(t))
    return t, signal


@pytest.fixture
def no_finger_signal():
    """Camera uncovered — very low brightness, near-zero variance."""
    t = np.linspace(0, 10, int(DEFAULT_FPS * 10), endpoint=False)
    signal = np.random.default_rng(7).normal(2.0, 0.005, len(t))
    return t, signal


@pytest.fixture
def flat_signal():
    """Perfectly constant signal — no variance whatsoever."""
    t = np.linspace(0, 10, int(DEFAULT_FPS * 10), endpoint=False)
    signal = np.full_like(t, 120.0)
    return t, signal


@pytest.fixture
def motion_artifact_signal():
    """Clean signal with injected sudden spikes (motion artefacts)."""
    t, signal = _make_ppg(72.0, amplitude=5.0, noise_std=0.1)
    rng = np.random.default_rng(123)
    # Inject 5 large spikes at random positions
    spike_positions = rng.choice(len(signal), size=5, replace=False)
    signal[spike_positions] += rng.choice([-1, 1], size=5) * 80.0
    return t, signal


@pytest.fixture
def short_signal():
    """Only 1.5 seconds of data — too short for reliable processing."""
    return _make_ppg(70.0, duration_sec=1.5)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  ROI Extraction Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestROIExtraction:
    def test_basic_extraction(self):
        """Green channel mean is computed correctly for centre ROI."""
        frames = np.ones((10, 100, 100, 3), dtype=np.float64) * 50
        frames[:, 40:60, 40:60, 1] = 200  # Bright green in centre
        means = IPPGProcessor.extract_roi(frames)
        assert len(means) == 10
        assert np.all(means > 100), "Centre ROI should capture the bright green patch"

    def test_wrong_dimensions(self):
        """Non-4D input should raise ValueError."""
        with pytest.raises(ValueError, match="4-D"):
            IPPGProcessor.extract_roi(np.ones((10, 100)))

    def test_insufficient_channels(self):
        """< 3 channels should raise ValueError."""
        with pytest.raises(ValueError, match="channels"):
            IPPGProcessor.extract_roi(np.ones((10, 50, 50, 2)))

    def test_custom_roi_fraction(self):
        """Larger ROI fraction should produce different means."""
        frames = np.zeros((5, 100, 100, 3))
        frames[:, :, :, 1] = np.random.default_rng(0).random((5, 100, 100)) * 255
        small_roi = IPPGProcessor.extract_roi(frames, roi_fraction=0.10)
        large_roi = IPPGProcessor.extract_roi(frames, roi_fraction=0.80)
        assert len(small_roi) == len(large_roi) == 5
        # Values should differ because different pixel regions are averaged
        assert not np.allclose(small_roi, large_roi)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Finger Detection Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestFingerDetection:
    def test_no_finger_dark(self, no_finger_signal):
        """Dark camera → NO_FINGER."""
        _, signal = no_finger_signal
        status = IPPGProcessor.validate_finger(signal)
        assert status == "NO_FINGER"

    def test_flat_signal(self, flat_signal):
        """Constant signal (no variance) → INVALID_SIGNAL."""
        _, signal = flat_signal
        status = IPPGProcessor.validate_finger(signal)
        assert status == "INVALID_SIGNAL"

    def test_valid_finger(self, clean_60bpm):
        """Clean PPG signal → valid."""
        _, signal = clean_60bpm
        status = IPPGProcessor.validate_finger(signal)
        assert status == "valid"

    def test_empty_signal(self):
        """Empty array → NO_FINGER."""
        status = IPPGProcessor.validate_finger(np.array([]))
        assert status == "NO_FINGER"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Motion Artifact Detection Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestMotionArtifacts:
    def test_clean_signal_no_artifacts(self, clean_60bpm):
        """A clean sine wave should have no motion artifacts."""
        _, signal = clean_60bpm
        is_clean, ratio, mask = IPPGProcessor.detect_motion_artifacts(signal)
        assert is_clean is True
        assert ratio < 0.05

    def test_spiked_signal_detects_artifacts(self, motion_artifact_signal):
        """Injected spikes should be flagged as artefacts."""
        _, signal = motion_artifact_signal
        is_clean, ratio, mask = IPPGProcessor.detect_motion_artifacts(signal)
        assert np.sum(mask) > 0, "Should detect at least some artifact frames"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Full Pipeline Tests (process_buffer)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestFullPipeline:
    def test_clean_60bpm(self, clean_60bpm):
        """Golden path: 60 BPM sine → valid, BPM ≈ 60, high confidence."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        assert res["status"] == "valid"
        assert 55.0 <= res["bpm"] <= 65.0, f"Expected ~60 BPM, got {res['bpm']}"
        assert res["signal_quality"] > 0.5
        assert res["confidence"] > 0.5

    def test_clean_80bpm(self, clean_80bpm):
        """80 BPM sine → valid, BPM ≈ 80."""
        t, signal = clean_80bpm
        res = IPPGProcessor.process_buffer(t, signal)

        assert res["status"] == "valid"
        assert 74.0 <= res["bpm"] <= 86.0, f"Expected ~80 BPM, got {res['bpm']}"

    def test_tachycardia(self, tachycardia_150bpm):
        """150 BPM (valid physiological range) → should produce reasonable BPM."""
        t, signal = tachycardia_150bpm
        res = IPPGProcessor.process_buffer(t, signal)

        if res["status"] == "valid":
            assert 130.0 <= res["bpm"] <= 170.0, f"Expected ~150 BPM, got {res['bpm']}"

    def test_bradycardia(self, bradycardia_45bpm):
        """45 BPM (near lower bound) → should produce BPM ≈ 45."""
        t, signal = bradycardia_45bpm
        res = IPPGProcessor.process_buffer(t, signal)

        if res["status"] == "valid":
            assert 40.0 <= res["bpm"] <= 52.0, f"Expected ~45 BPM, got {res['bpm']}"

    def test_no_finger_rejection(self, no_finger_signal):
        """Dark camera → NO_FINGER, bpm=0."""
        t, signal = no_finger_signal
        res = IPPGProcessor.process_buffer(t, signal)

        assert res["status"] in ("NO_FINGER", "INVALID_SIGNAL")
        assert res["bpm"] == 0

    def test_flat_signal_rejection(self, flat_signal):
        """Constant signal → INVALID_SIGNAL, bpm=0."""
        t, signal = flat_signal
        res = IPPGProcessor.process_buffer(t, signal)

        assert res["status"] == "INVALID_SIGNAL"
        assert res["bpm"] == 0

    def test_noisy_signal_rejection(self, noisy_signal):
        """Random noise → UNRELIABLE or INVALID_SIGNAL."""
        t, signal = noisy_signal
        res = IPPGProcessor.process_buffer(t, signal)

        assert res["status"] in ("UNRELIABLE", "INVALID_SIGNAL")
        if res["status"] == "UNRELIABLE":
            assert res["signal_quality"] < 0.5
            assert res["confidence"] < 0.5

    def test_motion_artifact_handling(self, motion_artifact_signal):
        """Signal with injected spikes should still attempt processing."""
        t, signal = motion_artifact_signal
        res = IPPGProcessor.process_buffer(t, signal)

        # Processing should complete (not crash)
        assert res["status"] in ("valid", "UNRELIABLE", "INVALID_SIGNAL")
        assert res["artifact_ratio"] >= 0.0

    def test_short_buffer(self, short_signal):
        """Buffer < 2 seconds → should not crash, likely INVALID_SIGNAL."""
        t, signal = short_signal
        res = IPPGProcessor.process_buffer(t, signal)

        # With very short data, status may be anything except "valid" with BPM
        assert "status" in res
        assert "bpm" in res

    def test_empty_input(self):
        """Empty arrays → INVALID_SIGNAL."""
        res = IPPGProcessor.process_buffer(np.array([]), np.array([]))
        assert res["status"] == "INVALID_SIGNAL"
        assert res["bpm"] == 0

    def test_bpm_never_exceeds_180(self, clean_60bpm):
        """BPM should never exceed physiological bounds."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)
        if res["bpm"] > 0:
            assert res["bpm"] <= 180.0

    def test_bpm_never_below_40_if_valid(self, clean_60bpm):
        """If status is valid, BPM should be ≥ 40."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)
        if res["status"] == "valid":
            assert res["bpm"] >= 40.0


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Response Structure Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestResponseStructure:
    def test_all_keys_present(self, clean_60bpm):
        """Response dict must contain all required top-level keys."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        required_keys = {"status", "bpm", "confidence", "signal_quality",
                         "fft_bpm", "artifact_ratio", "hrv", "time_series"}
        assert required_keys.issubset(res.keys())

    def test_hrv_keys(self, clean_60bpm):
        """HRV dict must contain RMSSD, SDNN, pNN50."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        hrv = res["hrv"]
        assert "rmssd" in hrv
        assert "sdnn" in hrv
        assert "pnn50" in hrv
        assert "mean_rr" in hrv

    def test_time_series_keys(self, clean_60bpm):
        """Time series dict must contain all expected arrays."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        ts = res["time_series"]
        assert "timestamps" in ts
        assert "raw_signal" in ts
        assert "filtered_signal" in ts
        assert "peaks" in ts
        assert "bpm_series" in ts
        assert "rr_intervals_ms" in ts

    def test_time_series_lengths_match(self, clean_60bpm):
        """Timestamps, raw_signal, and filtered_signal should have same length."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        ts = res["time_series"]
        assert len(ts["timestamps"]) == len(ts["raw_signal"]) == len(ts["filtered_signal"])


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  HRV Extraction Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestHRVExtraction:
    def test_perfect_sine_low_rmssd(self, clean_60bpm):
        """Perfect sine wave → RR intervals are uniform → low RMSSD."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)

        if res["status"] == "valid":
            assert res["hrv"]["rmssd"] < 80.0, \
                f"RMSSD should be low for perfect sine, got {res['hrv']['rmssd']}"

    def test_hrv_not_negative(self, clean_60bpm):
        """HRV metrics should never be negative."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)
        for key in ("rmssd", "sdnn", "pnn50"):
            assert res["hrv"][key] >= 0, f"{key} should be ≥ 0"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  FFT Cross-Validation Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestFFTCrossValidation:
    def test_agreement_on_clean_signal(self, clean_60bpm):
        """FFT BPM should agree closely with time-domain BPM for clean signal."""
        t, signal = clean_60bpm
        filtered = IPPGProcessor.preprocess_signal(signal)
        fft_bpm, conf = IPPGProcessor.cross_validate_fft(filtered, 60.0)
        assert abs(fft_bpm - 60.0) < 10.0, f"FFT BPM {fft_bpm} too far from 60"
        assert conf >= 0.7

    def test_disagreement_when_mismatched(self, clean_60bpm):
        """Claiming 120 BPM when signal is 60 BPM → low confidence."""
        _, signal = clean_60bpm
        filtered = IPPGProcessor.preprocess_signal(signal)
        _, conf = IPPGProcessor.cross_validate_fft(filtered, 120.0)
        assert conf <= 0.7, "FFT should disagree with 120 BPM for a 60 BPM signal"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Rolling BPM Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestRollingBPM:
    def test_rolling_bpm_populated(self, clean_60bpm):
        """Clean signal should produce a non-empty rolling BPM series."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)
        if res["status"] == "valid":
            assert len(res["time_series"]["bpm_series"]) > 0

    def test_rolling_bpm_within_bounds(self, clean_60bpm):
        """All rolling BPM values should be within physiological range."""
        t, signal = clean_60bpm
        res = IPPGProcessor.process_buffer(t, signal)
        for pt in res["time_series"]["bpm_series"]:
            assert 40.0 <= pt["bpm"] <= 180.0


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Signal Buffer Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestSignalBuffer:
    def test_basic_push_and_snapshot(self):
        """Push samples and retrieve them."""
        buf = IPPGSignalBuffer(max_duration_sec=5.0)
        for i in range(10):
            buf.push(float(i) * 0.1, 100.0 + i)

        ts, sig = buf.snapshot()
        assert len(ts) == 10
        assert len(sig) == 10

    def test_eviction(self):
        """Samples older than max_duration should be evicted."""
        buf = IPPGSignalBuffer(max_duration_sec=2.0)
        for i in range(100):
            buf.push(float(i) * 0.1, 50.0)  # 10 seconds total

        ts, sig = buf.snapshot()
        duration = ts[-1] - ts[0]
        assert duration <= 2.0 + 0.15, f"Expected ≤ 2 sec window, got {duration}"

    def test_push_batch(self):
        """Batch push should work identically to individual pushes."""
        buf = IPPGSignalBuffer(max_duration_sec=5.0)
        timestamps = [float(i) * 0.033 for i in range(30)]
        intensities = [100.0] * 30
        buf.push_batch(timestamps, intensities)

        assert buf.length == 30

    def test_clear(self):
        """Clear should empty the buffer."""
        buf = IPPGSignalBuffer()
        buf.push(0.0, 100.0)
        buf.push(1.0, 200.0)
        buf.clear()
        assert buf.length == 0
        assert buf.duration_sec == 0.0

    def test_empty_snapshot(self):
        """Snapshot of empty buffer should return empty arrays."""
        buf = IPPGSignalBuffer()
        ts, sig = buf.snapshot()
        assert len(ts) == 0
        assert len(sig) == 0


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  SQI Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestSQI:
    def test_clean_signal_high_sqi(self, clean_60bpm):
        """Clean sine → high SQI."""
        _, signal = clean_60bpm
        filtered = IPPGProcessor.preprocess_signal(signal)
        peaks = IPPGProcessor.detect_peaks(filtered)
        sqi = IPPGProcessor.compute_sqi(filtered, peaks=peaks)
        assert sqi > 0.3, f"Expected high SQI, got {sqi}"

    def test_noise_low_sqi(self, noisy_signal):
        """Random noise → low SQI."""
        _, signal = noisy_signal
        filtered = IPPGProcessor.preprocess_signal(signal)
        peaks = IPPGProcessor.detect_peaks(filtered)
        sqi = IPPGProcessor.compute_sqi(filtered, peaks=peaks)
        assert sqi < 0.7, f"Random noise SQI should be low, got {sqi}"

    def test_short_signal_zero_sqi(self):
        """Signal shorter than 2*fs frames → SQI = 0."""
        sqi = IPPGProcessor.compute_sqi(np.array([1.0, 2.0, 3.0]))
        assert sqi == 0.0


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  Backward Compatibility Tests
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━


class TestBackwardCompatibility:
    def test_legacy_alias(self, clean_60bpm):
        """process_ippg_buffer should produce the same result as process_buffer."""
        t, signal = clean_60bpm
        res_new = IPPGProcessor.process_buffer(t, signal)
        res_old = IPPGProcessor.process_ippg_buffer(t, signal)
        assert res_new["bpm"] == res_old["bpm"]
        assert res_new["status"] == res_old["status"]

    def test_empty_response_helper(self):
        """_empty_response helper should return valid structure."""
        res = IPPGProcessor._empty_response("NO_FINGER")
        assert res["status"] == "NO_FINGER"
        assert res["bpm"] == 0
        assert "hrv" in res
        assert "time_series" in res

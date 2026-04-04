"""
Backend Test Suite
==================
Unit tests for:
  - Feature extraction (no model needed)
  - CSV parser
  - Fusion service (sigmoid math)
  - Preprocessing (mocked model registry)

Run with:
    cd backend
    pytest tests/ -v

Requires pytest:
    pip install pytest
"""

from __future__ import annotations

import math
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# ─── Feature Extraction ───────────────────────────────────────────────────────

from app.utils.feature_extraction import (
    aggregate_window_features,
    compute_summary_stats,
    extract_window_features,
)


class TestExtractWindowFeatures:
    """Unit tests for the pure feature extraction function."""

    _HRS = [65, 68, 72, 70, 74, 71, 69, 66, 68, 70] * 6  # 60 samples
    _RRS = [923, 882, 833, 857, 811, 845, 870, 909, 882, 857] * 6
    _AX = [0.01] * 60
    _AY = [0.02] * 60
    _AZ = [9.80] * 60

    def test_returns_dict(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        assert isinstance(result, dict)

    def test_mean_hr_close_to_actual(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        expected = float(np.mean(self._HRS))
        assert abs(result["mean_hr"] - expected) < 0.01

    def test_rmssd_nonnegative(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        assert result["rmssd"] >= 0.0

    def test_sdnn_nonnegative(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        assert result["sdnn"] >= 0.0

    def test_spikes_count_integer(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ,
            spike_threshold=100.0,
        )
        assert isinstance(result["spikes_count"], int)
        assert result["spikes_count"] == 0  # all HRs < 100

    def test_spikes_count_with_spikes(self):
        hrs = [120, 115, 68, 70, 65] * 12  # 60 samples, 24 spikes
        result = extract_window_features(
            hrs, self._RRS, self._AX, self._AY, self._AZ,
            spike_threshold=100.0,
        )
        assert result["spikes_count"] == 24

    def test_movement_intensity_nonnegative(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        assert result["movement_intensity"] >= 0.0

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            extract_window_features([], [], [], [], [])

    def test_pnn50_range(self):
        result = extract_window_features(
            self._HRS, self._RRS, self._AX, self._AY, self._AZ
        )
        assert 0.0 <= result["pnn50"] <= 1.0


class TestAggregateWindowFeatures:
    def test_single_window(self):
        hrs = [70.0] * 60
        rrs = [857.0] * 60
        ax = [0.0] * 60
        ay = [0.0] * 60
        az = [9.81] * 60
        feats = extract_window_features(hrs, rrs, ax, ay, az)
        agg = aggregate_window_features([feats])
        assert abs(agg["mean_hr"] - 70.0) < 0.01

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            aggregate_window_features([])

    def test_sum_features_are_accumulated(self):
        hrs = [110, 68] * 30
        rrs = [545, 882] * 30
        ax = [0.0] * 60
        ay = [0.0] * 60
        az = [9.81] * 60
        f1 = extract_window_features(hrs, rrs, ax, ay, az, spike_threshold=100.0)
        f2 = extract_window_features(hrs, rrs, ax, ay, az, spike_threshold=100.0)
        agg = aggregate_window_features([f1, f2])
        # spikes_count should be summed, not averaged
        assert agg["spikes_count"] == f1["spikes_count"] + f2["spikes_count"]


class TestComputeSummaryStats:
    def test_basic(self):
        stats = compute_summary_stats([1.0, 2.0, 3.0, 4.0, 5.0])
        assert abs(stats["mean"] - 3.0) < 1e-9
        assert stats["min"] == 1.0
        assert stats["max"] == 5.0

    def test_empty(self):
        stats = compute_summary_stats([])
        assert stats["mean"] == 0.0


# ─── CSV Parser ───────────────────────────────────────────────────────────────

from app.utils.csv_parser import parse_csv_bytes


class TestCsvParser:
    _VALID_CSV = (
        "timestamp,heart_rate,rr_interval,accel_x,accel_y,accel_z\n"
        + "\n".join(
            f"2024-01-01T23:00:{i:02d}Z,70,857,0.01,0.02,9.80"
            for i in range(10)
        )
    ).encode()

    def test_valid_csv_returns_10_rows(self):
        rows, errors = parse_csv_bytes(self._VALID_CSV)
        assert len(errors) == 0
        assert len(rows) == 10

    def test_missing_column_returns_error(self):
        bad_csv = b"timestamp,heart_rate,rr_interval\n1,70,857\n" * 5
        rows, errors = parse_csv_bytes(bad_csv)
        assert len(errors) > 0
        assert any("missing" in e.lower() or "Missing" in e for e in errors)

    def test_too_few_rows_error(self):
        csv = (
            b"timestamp,heart_rate,rr_interval,accel_x,accel_y,accel_z\n"
            b"2024-01-01T00:00:00Z,70,857,0.01,0.02,9.80\n"
        )
        rows, errors = parse_csv_bytes(csv, min_rows=10)
        assert len(errors) > 0

    def test_invalid_utf8_returns_error(self):
        rows, errors = parse_csv_bytes(b"\xff\xfe bad bytes")
        assert len(errors) > 0

    def test_nan_rows_dropped(self):
        nan_csv = (
            b"timestamp,heart_rate,rr_interval,accel_x,accel_y,accel_z\n"
            b"2024,NaN,857,0.01,0.02,9.80\n" * 10
        )
        rows, errors = parse_csv_bytes(nan_csv)
        # All rows have NaN heart_rate so all dropped → too-few-rows error
        assert len(errors) > 0


# ─── Fusion Service ───────────────────────────────────────────────────────────

from app.services.fusion_service import _sigmoid, fuse


class TestSigmoidFusion:
    def test_sigmoid_at_zero(self):
        assert abs(_sigmoid(0.0) - 0.5) < 1e-9

    def test_sigmoid_positive_above_half(self):
        assert _sigmoid(1.0) > 0.5

    def test_sigmoid_negative_below_half(self):
        assert _sigmoid(-1.0) < 0.5

    def test_sigmoid_large_positive(self):
        assert abs(_sigmoid(100.0) - 1.0) < 1e-6

    def test_fuse_output_range(self):
        result = fuse(0.8, 0.6, w1=0.6, w2=0.4, bias=0.0)
        assert 0.0 <= result.final_risk <= 1.0

    def test_fuse_high_risk_label(self):
        result = fuse(0.9, 0.9, w1=0.6, w2=0.4, bias=0.0)
        assert result.risk_label == "High Risk"
        assert result.risk_level == "high"

    def test_fuse_low_risk_label(self):
        result = fuse(0.1, 0.1, w1=0.6, w2=0.4, bias=-2.0)
        assert result.risk_label == "Low Risk"

    def test_fuse_contributions_sum_approx_one(self):
        result = fuse(0.5, 0.5, w1=0.6, w2=0.4)
        total = result.static_contribution + result.ts_contribution
        assert abs(total - 1.0) < 0.01

    def test_fuse_default_weights_from_settings(self):
        from app.core.config import settings
        result = fuse(0.5, 0.5)
        assert result.fusion_weights["w1"] == settings.fusion_w1
        assert result.fusion_weights["w2"] == settings.fusion_w2

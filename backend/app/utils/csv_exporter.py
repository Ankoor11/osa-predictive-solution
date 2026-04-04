"""
CSV Export Utilities
=====================
Typed exporter class for HRV, Actinography, and combined feature datasets.
All exports are ISO-8601 timestamped and validated before writing.
"""

from __future__ import annotations

import csv
import io
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

# ─── Column schemas ─────────────────────────────────────────────────────────────

HRV_COLUMNS: List[str] = [
    "timestamp_iso8601", "window_id", "sample_count",
    "heart_rate_mean", "heart_rate_std",
    "rr_interval_mean", "rr_interval_std",
    "sdnn", "rmssd", "pnn50",
    "vlf_power", "lf_power", "hf_power", "lf_hf_ratio", "total_power",
    "sample_entropy", "dfa_alpha1", "dfa_alpha2",
    "signal_quality_score", "data_validity", "notes",
]

ACTINOGRAPHY_COLUMNS: List[str] = [
    "timestamp_iso8601", "window_id", "sample_count",
    "total_activity_count", "mean_acceleration", "peak_acceleration",
    "acceleration_variability", "movement_duration_sec",
    "movement_duration_percent", "activity_level_class",
    "rest_period_duration", "activity_bouts", "fragmentation_index",
    "x_dominance", "y_dominance", "z_dominance",
    "immobility_index", "movement_arousal_count",
    "jerk_index", "postural_change_frequency",
    "signal_quality_score", "data_validity", "notes",
]

COMBINED_COLUMNS: List[str] = [
    "timestamp_iso8601",
    "heart_rate", "sdnn", "rmssd", "pnn50", "lf_hf_ratio",
    "total_activity_count", "mean_acceleration", "activity_level",
    "immobility_index", "dfa_alpha1", "sample_entropy",
    "postural_change_frequency", "combined_quality_score",
]


# ─── Exporter ───────────────────────────────────────────────────────────────────

class CSVExporter:
    """Export HRV / Actinography / combined metrics to CSV."""

    def __init__(
        self,
        export_dir: str = "exports",
        delimiter: str = ",",
        encoding: str = "utf-8",
        include_timestamps: bool = True,
    ) -> None:
        self.export_dir = export_dir
        self.delimiter = delimiter
        self.encoding = encoding
        self.include_timestamps = include_timestamps
        os.makedirs(export_dir, exist_ok=True)

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _to_dataframe(
        self, rows: List[Dict[str, Any]], columns: List[str]
    ) -> pd.DataFrame:
        df = pd.DataFrame(rows)
        # Add any missing columns with NaN, keep declared order
        for col in columns:
            if col not in df.columns:
                df[col] = None
        return df[columns]

    def _write(self, df: pd.DataFrame, path: str) -> str:
        df.to_csv(path, index=False, sep=self.delimiter, encoding=self.encoding)
        logger.info("Exported %d rows → %s", len(df), path)
        return path

    def _validate(self, df: pd.DataFrame, required: List[str]) -> bool:
        missing = [c for c in required if c not in df.columns]
        if missing:
            logger.warning("Missing columns in export: %s", missing)
        nulls = df.isnull().sum().sum()
        if nulls > 0:
            logger.debug("%d NaN cells in export.", nulls)
        return True

    # ── Public API ────────────────────────────────────────────────────────────

    def export_hrv_metrics(
        self,
        rows: List[Dict[str, Any]],
        filename: Optional[str] = None,
    ) -> str:
        """Write HRV metrics to CSV.  Returns the file path written."""
        filename = filename or f"hrv_metrics_{self._ts()}.csv"
        path = os.path.join(self.export_dir, filename)
        df = self._to_dataframe(rows, HRV_COLUMNS)
        self._validate(df, HRV_COLUMNS)
        return self._write(df, path)

    def export_actinography_metrics(
        self,
        rows: List[Dict[str, Any]],
        filename: Optional[str] = None,
    ) -> str:
        """Write Actinography metrics to CSV.  Returns the file path written."""
        filename = filename or f"actinography_metrics_{self._ts()}.csv"
        path = os.path.join(self.export_dir, filename)
        df = self._to_dataframe(rows, ACTINOGRAPHY_COLUMNS)
        self._validate(df, ACTINOGRAPHY_COLUMNS)
        return self._write(df, path)

    def export_combined_features(
        self,
        rows: List[Dict[str, Any]],
        filename: Optional[str] = None,
    ) -> str:
        """Write merged HRV + Actinography feature rows to CSV."""
        filename = filename or f"combined_features_{self._ts()}.csv"
        path = os.path.join(self.export_dir, filename)
        df = self._to_dataframe(rows, COMBINED_COLUMNS)
        self._validate(df, COMBINED_COLUMNS)
        return self._write(df, path)

    def to_csv_bytes(
        self,
        rows: List[Dict[str, Any]],
        columns: List[str],
    ) -> bytes:
        """Return CSV as raw bytes (for streaming HTTP response)."""
        df = self._to_dataframe(rows, columns)
        buf = io.StringIO()
        df.to_csv(buf, index=False, sep=self.delimiter)
        return buf.getvalue().encode(self.encoding)

    @staticmethod
    def validate_csv_integrity(path: str, expected_columns: List[str]) -> bool:
        """Basic post-write integrity check.  Returns True if valid."""
        try:
            df = pd.read_csv(path)
            missing = [c for c in expected_columns if c not in df.columns]
            if missing:
                logger.error("CSV missing columns: %s", missing)
                return False
            logger.info("CSV integrity OK – %d rows, %d cols", len(df), len(df.columns))
            return True
        except Exception as exc:
            logger.error("CSV validation failed: %s", exc)
            return False

    @staticmethod
    def _ts() -> str:
        return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

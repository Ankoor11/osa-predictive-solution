"""
CSV Parser Utility
==================
Handles multipart CSV upload from the frontend.  Validates required columns,
converts types, and returns a clean list of ``TimeSeriesFrame``-compatible dicts.

Design notes
------------
* Uses ``pandas.read_csv`` with a ``StringIO`` wrapper – avoids writing to
  disk (``UploadFile`` gives us an async byte-stream).
* Sanitises NaN / Inf values before returning.
* Returns structured errors instead of raising raw exceptions.
"""

from __future__ import annotations

import io
import logging
from typing import Any, Dict, List, Tuple

import pandas as pd

logger = logging.getLogger(__name__)

_REQUIRED_COLUMNS = {
    "heart_rate",
    "rr_interval",
    "accel_x",
    "accel_y",
    "accel_z",
}
_OPTIONAL_COLUMNS = {"timestamp"}
_NUMERIC_COLUMNS = [
    "heart_rate", "rr_interval", "accel_x", "accel_y", "accel_z"
]


def parse_csv_bytes(
    raw_bytes: bytes,
    *,
    min_rows: int = 10,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse raw CSV bytes into a list of row dicts.

    Parameters
    ----------
    raw_bytes:
        Raw file content from an ``UploadFile`` read.
    min_rows:
        Minimum number of valid data rows required.

    Returns
    -------
    rows : list of dict
        Cleaned rows ready to be converted to ``TimeSeriesFrame`` objects.
    errors : list of str
        Validation / parsing error messages. Empty on success.
    """
    errors: List[str] = []

    # ── Decode ────────────────────────────────────────────────────────────────
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        errors.append("File is not valid UTF-8.  Save the CSV with UTF-8 encoding.")
        return [], errors

    # ── Parse ─────────────────────────────────────────────────────────────────
    try:
        df = pd.read_csv(io.StringIO(text))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"CSV parsing failed: {exc}")
        return [], errors

    # ── Column validation ─────────────────────────────────────────────────────
    df.columns = [c.strip().lower() for c in df.columns]
    missing = _REQUIRED_COLUMNS - set(df.columns)
    if missing:
        errors.append(
            f"Missing required columns: {sorted(missing)}.  "
            f"Required: {sorted(_REQUIRED_COLUMNS)}"
        )
        return [], errors

    # ── Type coercion + NaN drop ──────────────────────────────────────────────
    for col in _NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    original_len = len(df)
    df = df.dropna(subset=_NUMERIC_COLUMNS)
    # Replace infinities
    df = df.replace([float("inf"), float("-inf")], pd.NA).dropna(subset=_NUMERIC_COLUMNS)

    dropped = original_len - len(df)
    if dropped:
        logger.warning("Dropped %d rows with NaN/Inf values from uploaded CSV", dropped)

    # ── Minimum row count ─────────────────────────────────────────────────────
    if len(df) < min_rows:
        errors.append(
            f"Only {len(df)} valid rows after cleaning; need at least {min_rows}."
        )
        return [], errors

    # ── Build output ──────────────────────────────────────────────────────────
    keep_cols = list(_REQUIRED_COLUMNS | (_OPTIONAL_COLUMNS & set(df.columns)))
    rows: List[Dict[str, Any]] = df[keep_cols].to_dict(orient="records")

    # Normalise timestamp column name casing
    for row in rows:
        if "timestamp" not in row:
            row["timestamp"] = None

    logger.info("CSV parsed successfully: %d rows", len(rows))
    return rows, errors

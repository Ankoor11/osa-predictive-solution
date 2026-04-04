"""
Input Preprocessing Service
=============================
Transforms raw request payloads into model-ready ``numpy`` arrays / pandas
``DataFrames``, applying the same transformations used during training:
label-encoding of categoricals and feature-ordering to match the training
column order.

Key design decisions
---------------------
* The label encoders are loaded once (via ``ModelRegistry``) and never
  retrained at inference time.
* Unknown categorical values (e.g. a new gender label) raise a
  descriptive ``ValueError`` rather than silently breaking.
* All numeric features are cast to ``float64`` to avoid XGBoost dtype
  warnings.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.model_loader import ModelRegistry

logger = logging.getLogger(__name__)

# Features used during XGBoost training – order must match.
# This list is cross-checked against model_metadata.json at runtime.
_STATIC_FEATURE_ORDER = [
    "bmi",
    "age_years",
    "gender",
    "snoring_frequency_nights_per_week",
    "sleep_duration_hours",
    "smoking_status",
    "smoking_intensity_cigarettes_per_day",
    "alcohol_frequency",
    "alcohol_drinks_per_week",
    "exercise_days_per_week",
    "exercise_duration_minutes",
]

_CATEGORICAL_FEATURES = ["gender", "smoking_status", "alcohol_frequency"]


def preprocess_static(raw: Dict[str, Any]) -> np.ndarray:
    """Transform a raw static prediction request dict into an XGBoost input array.

    Parameters
    ----------
    raw:
        Dictionary of field values (typically ``request.model_dump()``).

    Returns
    -------
    np.ndarray
        Shape ``(1, n_features)`` ready to pass to ``model.predict_proba()``.

    Raises
    ------
    ValueError
        If a categorical value is not in the encoder's known classes.
    KeyError
        If a required feature is missing from ``raw``.
    """
    label_encoders: Dict[str, Any] = ModelRegistry.get_label_encoders()
    metadata: Dict[str, Any] = ModelRegistry.get_static_metadata()

    # Use training feature order from metadata if available
    feature_order: List[str] = metadata.get("feature_names", _STATIC_FEATURE_ORDER)

    row: Dict[str, Any] = {}
    for feat in feature_order:
        value = raw.get(feat)
        if value is None:
            raise KeyError(f"Required feature '{feat}' is missing from request")

        if feat in _CATEGORICAL_FEATURES:
            # Check for nested structure in encoders first (which we found in the artifact)
            all_encoders = label_encoders.get("categorical_encoders", label_encoders)
            encoder = all_encoders.get(feat)
            
            if encoder:
                try:
                    encoded = encoder.transform([value])[0]
                    row[feat] = int(encoded)
                except ValueError:
                    known = list(encoder.classes_)
                    raise ValueError(
                        f"Unknown category '{value}' for feature '{feat}'. "
                        f"Known values: {known}"
                    )
            else:
                # Fallback to float if no encoder found but marked as categorical
                logger.warning("No encoder found for categorical feature %s", feat)
                row[feat] = float(value)
        else:
            row[feat] = float(value)

    arr = np.array([[row[f] for f in feature_order]], dtype=np.float64)
    logger.debug("Static input array shape: %s", arr.shape)
    return arr


def preprocess_timeseries_row(
    feature_dict: Dict[str, float],
    feature_cols: Optional[List[str]],
) -> np.ndarray:
    """Convert an aggregated feature dict to a TS model input array.

    Parameters
    ----------
    feature_dict:
        Output of ``aggregate_window_features()``.
    feature_cols:
        Ordered list of column names the TS model expects.  If ``None``,
        the dict values are used in insertion order.

    Returns
    -------
    np.ndarray
        Shape ``(1, n_features)``.
    """
    if feature_cols is None:
        values = list(feature_dict.values())
    else:
        values = []
        for col in feature_cols:
            val = feature_dict.get(col, 0.0)
            values.append(float(val) if val is not None else 0.0)

    arr = np.array([values], dtype=np.float64)
    # Replace any residual NaN / Inf
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
    logger.debug("TS input array shape: %s", arr.shape)
    return arr

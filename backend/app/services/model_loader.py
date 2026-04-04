"""
Model Registry (Singleton Loader)
===================================
Loads **all** ML artefacts exactly once during application startup via the
FastAPI ``lifespan`` hook.  Every inference service imports the ``ModelRegistry``
class and calls ``ModelRegistry.get_static_model()`` etc. – there is no
per-request disk I/O.

Supported artefact formats
---------------------------
* ``.pkl`` / ``.joblib`` – scikit-learn / XGBoost pipelines
* ``.json`` – XGBoost native format OR plain metadata

Design choices
--------------
* ``_loaded`` flag prevents accidental double-loading during tests.
* Graceful degradation: if the time-series model file is missing, a warning
  is logged and ``get_ts_model()`` will return ``None``.  Routes that need it
  must check for ``None`` and return a 503 with a structured error.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import joblib
import xgboost as xgb

from app.core.config import settings

logger = logging.getLogger(__name__)

# Resolve paths relative to the *project root* (two levels above this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def _resolve(path_str: str) -> Path:
    """Resolve a possibly-relative path against the project root."""
    p = Path(path_str)
    if p.is_absolute():
        return p
    return (_PROJECT_ROOT / p).resolve()


class ModelRegistry:
    """Singleton that holds all loaded model artefacts in class-level attributes."""

    _loaded: bool = False

    # Static model artefacts
    _static_model: Optional[Any] = None          # XGBoost Booster or sklearn pipeline
    _label_encoders: Optional[Dict[str, Any]] = None
    _static_metadata: Optional[Dict[str, Any]] = None

    # Time-series model artefact
    _ts_model: Optional[Any] = None
    _ts_feature_cols: Optional[list] = None

    # ── Public API ───────────────────────────────────────────────────────────────

    @classmethod
    def load_all(cls) -> None:
        """Load every artefact.  Safe to call multiple times (idempotent)."""
        if cls._loaded:
            logger.warning("ModelRegistry.load_all() called while already loaded – skipping")
            return

        cls._load_static_model()
        cls._load_ts_model()
        cls._loaded = True

    @classmethod
    def status(cls) -> str:
        """Return a human-readable summary of what is loaded."""
        parts = []
        parts.append("static=✓" if cls._static_model is not None else "static=✗")
        parts.append("ts=✓" if cls._ts_model is not None else "ts=✗(optional)")
        return ", ".join(parts)

    @classmethod
    def get_static_model(cls) -> Any:
        """Return the loaded static (XGBoost) model; raise RuntimeError if missing."""
        if cls._static_model is None:
            raise RuntimeError(
                "Static model not loaded.  Ensure model_artifacts/xgboost_model.pkl exists."
            )
        return cls._static_model

    @classmethod
    def get_label_encoders(cls) -> Dict[str, Any]:
        """Return label encoders dict; raise RuntimeError if missing."""
        if cls._label_encoders is None:
            raise RuntimeError("Label encoders not loaded.")
        return cls._label_encoders

    @classmethod
    def get_static_metadata(cls) -> Dict[str, Any]:
        """Return model metadata dict."""
        if cls._static_metadata is None:
            raise RuntimeError("Static model metadata not loaded.")
        return cls._static_metadata

    @classmethod
    def get_ts_model(cls) -> Optional[Any]:
        """Return the TS model, or ``None`` if it was not found at startup."""
        return cls._ts_model

    @classmethod
    def get_ts_feature_cols(cls) -> Optional[list]:
        """Return the ordered list of feature column names for the TS model."""
        return cls._ts_feature_cols

    # ── Private loaders ──────────────────────────────────────────────────────────

    @classmethod
    def _load_static_model(cls) -> None:
        """Load XGBoost model + label encoders + metadata."""
        model_path = _resolve(settings.static_model_path)
        encoder_path = _resolve(settings.static_label_encoder_path)
        metadata_path = _resolve(settings.static_model_metadata_path)

        # Model
        if not model_path.exists():
            raise FileNotFoundError(
                f"Static model not found at {model_path}.  "
                "Run training notebooks first or copy the artefact."
            )
        try:
            cls._static_model = joblib.load(model_path)
            logger.info("Static model loaded from %s", model_path)
        except Exception as exc:
            raise RuntimeError(f"Failed to load static model: {exc}") from exc

        # Label encoders
        if encoder_path.exists():
            try:
                cls._label_encoders = joblib.load(encoder_path)
                logger.info("Label encoders loaded from %s", encoder_path)
            except Exception as exc:
                logger.warning("Label encoders failed to load: %s – continuing", exc)
                cls._label_encoders = {}
        else:
            logger.warning("Label encoder file not found at %s – using empty dict", encoder_path)
            cls._label_encoders = {}

        # Metadata
        if metadata_path.exists():
            with open(metadata_path) as f:
                cls._static_metadata = json.load(f)
            logger.info("Model metadata loaded from %s", metadata_path)
        else:
            logger.warning("Metadata file not found at %s – features list will be inferred", metadata_path)
            cls._static_metadata = {}

    @classmethod
    def _load_ts_model(cls) -> None:
        """Load optional time-series model and feature column list."""
        ts_path = _resolve(settings.ts_model_path)
        ts_cols_path = _resolve(settings.ts_feature_cols_path)

        # Feature columns (JSON list)
        if ts_cols_path.exists():
            with open(ts_cols_path) as f:
                cls._ts_feature_cols = json.load(f)
            logger.info("TS feature columns loaded (%d cols) from %s", len(cls._ts_feature_cols), ts_cols_path)
        else:
            logger.warning("TS feature cols file not found at %s", ts_cols_path)

        # TS model (optional – may not exist yet)
        if ts_path.exists():
            try:
                cls._ts_model = joblib.load(ts_path)
                logger.info("Time-series model loaded from %s", ts_path)
            except Exception as exc:
                logger.warning("TS model load failed: %s – ts_risk will default to 0.5", exc)
        else:
            logger.warning(
                "TS model not found at %s – time-series endpoint will return heuristic scores",
                ts_path,
            )

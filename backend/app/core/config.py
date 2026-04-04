"""
Application Settings
====================
Reads configuration from the `.env` file (or real environment variables) using
Pydantic-Settings v2.  All downstream modules import `settings` from here — no
`os.getenv()` calls scattered around the codebase.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).parent.parent.parent / ".env"


class Settings(BaseSettings):
    """Central configuration object – values are read from `.env` first,
    then from actual environment variables (env vars take precedence)."""

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Server ─────────────────────────────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000
    reload: bool = False
    log_level: str = "info"

    # ── CORS ───────────────────────────────────────────────────────────────────
    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, v: object) -> List[str]:
        """Accept either a comma-separated string or a list."""
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v  # type: ignore[return-value]

    # ── Model Paths ────────────────────────────────────────────────────────────
    static_model_path: str = "../model_artifacts/xgboost_model.pkl"
    static_label_encoder_path: str = "../model_artifacts/label_encoders.pkl"
    static_model_metadata_path: str = "../model_artifacts/model_metadata.json"
    ts_model_path: str = "../models/ts_model.pkl"
    ts_feature_cols_path: str = "../osa_feature_cols.json"

    # ── Fusion ─────────────────────────────────────────────────────────────────
    fusion_w1: float = 0.6
    fusion_w2: float = 0.4
    fusion_bias: float = 0.0

    # ── Feature Extraction ────────────────────────────────────────────────────
    window_size: int = 60
    window_step: int = 30
    hr_spike_threshold: float = 100.0

    # ── WebSocket ─────────────────────────────────────────────────────────────
    ws_window_size: int = 60
    ws_push_interval: int = 10

    # ── Versioning ────────────────────────────────────────────────────────────
    model_version: str = "1.0.0"


settings = Settings()

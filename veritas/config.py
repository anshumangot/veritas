"""Paths and limits. All runtime data lives under one directory (override with VERITAS_DATA_DIR)."""
from __future__ import annotations
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def data_dir() -> Path:
    path = Path(os.environ.get("VERITAS_DATA_DIR", PROJECT_ROOT / "data")).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path

"""Synthetic price series used to test the pipeline (NOT market data)."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd


def write_sample_prices(path: Path, n: int = 500, seed: int = 7) -> Path:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-02", periods=n)
    prices = 100 * np.cumprod(1 + rng.normal(0.0003, 0.012, size=n))
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"date": dates.date, "close": prices.round(6)}).to_csv(path, index=False)
    return path

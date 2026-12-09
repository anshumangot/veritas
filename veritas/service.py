"""Application service shared by CLI and API."""
from __future__ import annotations
import json
import shutil
from pathlib import Path

from .config import PROJECT_ROOT, data_dir
from .integrity import canonical_json_hash, sha256_bytes, sha256_file, source_tree_hash
from .quant import backtest_ma, load_prices
from .registry import FIELDS, LocalRegistry


def build_config(fast: int, slow: int, cost_bps: float, risk_free_rate: float) -> dict:
    return {
        "strategy": "moving_average_crossover_long_cash",
        "fast_window": fast,
        "slow_window": slow,
        "transaction_cost_bps": cost_bps,
        "annual_risk_free_rate": risk_free_rate,
        "trading_days_per_year": 252,
        "signal_execution": "next_observation",
    }


def report_bytes(report: dict) -> bytes:
    return json.dumps(report, indent=2, sort_keys=True).encode("utf-8")


def code_hash() -> str:
    return source_tree_hash(PROJECT_ROOT / "veritas")


def run_experiment(data_path: str | Path, fast: int, slow: int, cost_bps: float = 5.0,
                   risk_free_rate: float = 0.0) -> dict:
    """Run a backtest and compute all four fingerprints without registering anything."""
    prices = load_prices(str(data_path))
    config = build_config(fast, slow, cost_bps, risk_free_rate)
    report = backtest_ma(prices, fast, slow, cost_bps, risk_free_rate)
    return {
        "config": config,
        "report": report,
        "hashes": {
            "code_hash": code_hash(),
            "dataset_hash": sha256_file(data_path),
            "config_hash": canonical_json_hash(config),
            "report_hash": sha256_bytes(report_bytes(report)),
        },
    }


def create_experiment(data_path: str | Path, fast: int, slow: int, cost_bps: float = 5.0,
                      risk_free_rate: float = 0.0, registry_path: str | Path | None = None):
    """Run, archive dataset + report (content-addressed), and register the fingerprints."""
    run = run_experiment(data_path, fast, slow, cost_bps, risk_free_rate)
    h, report = run["hashes"], run["report"]
    root = data_dir()
    (root / "datasets").mkdir(exist_ok=True)
    (root / "reports").mkdir(exist_ok=True)
    dataset_file = root / "datasets" / f"{h['dataset_hash'][:16]}.csv"
    if not dataset_file.exists():
        shutil.copyfile(data_path, dataset_file)
    report_file = root / "reports" / f"{h['report_hash'][:16]}.json"
    report_file.write_bytes(report_bytes(report))
    record = {
        "name": f"MA_CROSSOVER_{fast}_{slow}",
        **h,
        "config": run["config"],
        "metrics": {k: v for k, v in report.items() if k != "equity_curve"},
        "dataset_file": str(dataset_file),
        "report_file": str(report_file),
    }
    return LocalRegistry(registry_path).register(record), report


def verify_experiment(experiment_id: int, data_path: str | Path | None = None,
                      registry_path: str | Path | None = None) -> dict:
    """Independently RECOMPUTE every fingerprint and compare with the registered ones."""
    reg = LocalRegistry(registry_path)
    record = reg.get(experiment_id)
    if record is None:
        raise KeyError(experiment_id)
    data = Path(data_path) if data_path else Path(record.get("dataset_file", ""))
    if not data.is_file():
        raise FileNotFoundError("Archived dataset is missing; supply the original CSV to verify")
    cfg = record["config"]
    run = run_experiment(data, cfg["fast_window"], cfg["slow_window"],
                         cfg["transaction_cost_bps"], cfg["annual_risk_free_rate"])
    result = reg.verify(experiment_id, run["hashes"])
    result["recomputed"] = run["hashes"]
    return result

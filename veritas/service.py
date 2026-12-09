"""Application service shared by CLI and API."""
from __future__ import annotations
import json
import platform
import shutil
import tempfile
import zipfile
from pathlib import Path

import numpy
import pandas

from .config import PROJECT_ROOT, data_dir
from .integrity import canonical_json_hash, sha256_bytes, sha256_file, source_tree_hash
from .quant import backtest_ma, load_prices
from .registry import FIELDS, LocalRegistry, compute_record_hash
from .signing import verify_signature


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


def environment() -> dict:
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "pandas": pandas.__version__, "platform": platform.system()}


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
        "environment": environment(),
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
    chain = reg.check_chain()
    result["chain_ok"] = chain["ok"]
    result["chain"] = chain
    result["environment_match"] = record.get("environment") in (None, environment())
    result["verified"] = result["verified"] and chain["ok"]
    return result


def export_bundle(experiment_id: int, out_path: str | Path, registry_path: str | Path | None = None) -> Path:
    """Zip record + dataset + report so a third party can verify offline, without our registry."""
    record = LocalRegistry(registry_path).get(experiment_id)
    if record is None:
        raise KeyError(experiment_id)
    out = Path(out_path)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("record.json", json.dumps(record, indent=2, sort_keys=True))
        z.write(record["dataset_file"], "dataset.csv")
        z.write(record["report_file"], "report.json")
        z.writestr("VERIFY.md", "Run: python -m veritas.cli verify-bundle <this file>.zip\n"
                   "Needs the Veritas source (same version) installed. Checks dataset, config, report and the signature.\n")
    return out


def verify_bundle(bundle_path: str | Path) -> dict:
    """Verify a proof bundle independently of the registry that produced it."""
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(bundle_path) as z:
        z.extractall(tmp)
        record = json.loads((Path(tmp) / "record.json").read_text())
        cfg = record["config"]
        run = run_experiment(Path(tmp) / "dataset.csv", cfg["fast_window"], cfg["slow_window"],
                             cfg["transaction_cost_bps"], cfg["annual_risk_free_rate"])
    checks = {f: run["hashes"][f] == record[f] for f in FIELDS}
    checks["record_hash"] = compute_record_hash(record) == record.get("record_hash")
    checks["signature"] = bool(record.get("signature")) and verify_signature(
        record.get("public_key", ""), record["signature"], record.get("record_hash", ""))
    return {"experiment_id": record["id"], "verified": all(checks.values()), "checks": checks,
            "signer_public_key": record.get("public_key")}

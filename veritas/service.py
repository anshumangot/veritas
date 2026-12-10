"""run, register, verify, export"""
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
from .quant import backtest_ma, load_prices, validate_parameters
from . import chain as chainmod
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
        "signal_execution": "next_observation",   # so changing it changes the config hash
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


def archive_dataset(data_path: str | Path, dataset_hash: str) -> Path:
    """saved under its hash so it's never overwritten"""
    folder = data_dir() / "datasets"
    folder.mkdir(exist_ok=True)
    target = folder / f"{dataset_hash[:16]}.csv"
    if not target.exists():
        shutil.copyfile(data_path, target)
    return target


def preregister(data_path: str | Path, fast: int, slow: int, cost_bps: float = 5.0,
                risk_free_rate: float = 0.0, hypothesis: str = "",
                registry_path: str | Path | None = None) -> dict:
    prices = load_prices(str(data_path))
    validate_parameters(prices, fast, slow, cost_bps, risk_free_rate)
    config = build_config(fast, slow, cost_bps, risk_free_rate)
    dataset_hash = sha256_file(data_path)
    record = {
        "kind": "preregistration",
        "name": f"PLAN_MA_{fast}_{slow}",
        "hypothesis": hypothesis.strip()[:1000],
        "code_hash": code_hash(),
        "dataset_hash": dataset_hash,
        "config_hash": canonical_json_hash(config),
        "config": config,
        "environment": environment(),
        "dataset_file": str(archive_dataset(data_path, dataset_hash)),
    }
    return LocalRegistry(registry_path).register(record)


def create_experiment(data_path: str | Path, fast: int, slow: int, cost_bps: float = 5.0,
                      risk_free_rate: float = 0.0, registry_path: str | Path | None = None,
                      prereg_id: int | None = None):
    """if prereg_id is given the run has to match that plan"""
    run = run_experiment(data_path, fast, slow, cost_bps, risk_free_rate)
    h, report = run["hashes"], run["report"]
    reg = LocalRegistry(registry_path)
    if prereg_id is not None:
        plan = reg.get(prereg_id)
        if plan is None or plan.get("kind") != "preregistration":
            raise ValueError(f"#{prereg_id} is not a registered plan")
        if plan["config_hash"] != h["config_hash"] or plan["dataset_hash"] != h["dataset_hash"]:
            raise ValueError(f"This run does not match plan #{prereg_id}: parameters or data differ from what was locked")
    root = data_dir()
    (root / "reports").mkdir(exist_ok=True)
    dataset_file = archive_dataset(data_path, h["dataset_hash"])
    report_file = root / "reports" / f"{h['report_hash'][:16]}.json"
    report_file.write_bytes(report_bytes(report))
    record = {
        "kind": "experiment",
        "name": f"MA_CROSSOVER_{fast}_{slow}",
        **({"prereg_id": prereg_id} if prereg_id is not None else {}),
        **h,
        "config": run["config"],
        "environment": environment(),
        "metrics": {k: v for k, v in report.items() if k != "equity_curve"},
        "dataset_file": str(dataset_file),
        "report_file": str(report_file),
    }
    return reg.register(record), report


def verify_experiment(experiment_id: int, data_path: str | Path | None = None,
                      registry_path: str | Path | None = None, anchor=None) -> dict:
    """rerun and compare all four hashes, plus the chain, the plan and the anchor"""
    reg = LocalRegistry(registry_path)
    record = reg.get(experiment_id)
    if record is None:
        raise KeyError(experiment_id)
    if record.get("kind") == "study":
        raise ValueError("This is a study record. Verify it with: python scripts/run_selection_study.py --verify ID")
    data = Path(data_path) if data_path else Path(record.get("dataset_file", ""))
    if not data.is_file():
        raise FileNotFoundError("Archived dataset is missing; supply the original CSV to verify")
    if record.get("kind") == "preregistration":
        checks = {"dataset_hash": sha256_file(data) == record["dataset_hash"],
                  "config_hash": canonical_json_hash(record["config"]) == record["config_hash"]}
        chain = reg.check_chain()
        return {"experiment_id": experiment_id, "kind": "preregistration", "checks": checks,
                "chain_ok": chain["ok"], "chain": chain, "verified": all(checks.values()) and chain["ok"]}
    if not record.get("config"):
        raise ValueError("Hash-only record cannot be recomputed")
    cfg = record["config"]
    run = run_experiment(data, cfg["fast_window"], cfg["slow_window"],
                         cfg["transaction_cost_bps"], cfg["annual_risk_free_rate"])
    result = reg.verify(experiment_id, run["hashes"])
    result["recomputed"] = run["hashes"]
    chain = reg.check_chain()
    result["chain_ok"] = chain["ok"]
    result["chain"] = chain
    # different python/pandas can shift floats slightly, so this is shown separately
    result["environment_match"] = record.get("environment") in (None, environment())
    result["verified"] = result["verified"] and chain["ok"]
    if record.get("prereg_id") is not None:
        plan = reg.get(record["prereg_id"])
        matches = bool(plan and plan.get("kind") == "preregistration" and plan["id"] < record["id"]
                       and plan["config_hash"] == record["config_hash"]
                       and plan["dataset_hash"] == record["dataset_hash"])
        result["prereg"] = {"id": record["prereg_id"], "matches": matches}
        result["verified"] = result["verified"] and matches
    result["onchain"] = check_onchain(experiment_id, run["hashes"], anchor)
    if result["onchain"]["anchored"] and not result["onchain"]["checked"]:
        result["verified"] = False
    if result["onchain"]["checked"]:
        result["verified"] = result["verified"] and result["onchain"]["match"]
    return result


def check_onchain(experiment_id: int, hashes: dict, anchor=None) -> dict:
    stored = chainmod.load_anchors().get(experiment_id)
    if stored is None:
        return {"anchored": False, "checked": False}
    anchor = anchor or chainmod.from_env()
    if anchor is None:
        return {"anchored": True, "checked": False, "tx_hash": stored["tx_hash"], "reason": "no chain configured"}
    try:
        match = anchor.matches(stored["onchain_id"], hashes)
    except Exception as exc:
        return {"anchored": True, "checked": False, "tx_hash": stored["tx_hash"], "reason": str(exc)[:120]}
    return {"anchored": True, "checked": True, "match": match, "tx_hash": stored["tx_hash"]}


def anchor_experiment(experiment_id: int, anchor=None, registry_path: str | Path | None = None) -> dict:
    record = LocalRegistry(registry_path).get(experiment_id)
    if record is None:
        raise KeyError(experiment_id)
    if not record.get("config") or record.get("kind") == "hash_only":
        raise ValueError("Only computed experiments can be anchored")
    if record.get("kind") == "preregistration":
        raise ValueError("Anchor the experiment, not the plan")
    if record.get("kind") == "study":
        raise ValueError("Studies cannot be anchored; anchor an experiment")
    if experiment_id in chainmod.load_anchors():
        raise ValueError("Already anchored")
    anchor = anchor or chainmod.from_env()
    if anchor is None:
        raise ValueError("No chain configured: set VERITAS_RPC_URL, VERITAS_PRIVATE_KEY and VERITAS_CONTRACT")
    result = anchor.anchor(record)
    chainmod.save_anchor(result)
    return result


def export_bundle(experiment_id: int, out_path: str | Path, registry_path: str | Path | None = None) -> Path:
    record = LocalRegistry(registry_path).get(experiment_id)
    if record is None:
        raise KeyError(experiment_id)
    if record.get("kind") == "preregistration":
        raise ValueError("Plans have no report to bundle")
    if record.get("kind") == "study":
        raise ValueError("Only experiments can be bundled, not studies")
    if not record.get("dataset_file") or not record.get("report_file"):
        raise ValueError("Hash-only record has no proof bundle")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("record.json", json.dumps(record, indent=2, sort_keys=True))
        z.write(record["dataset_file"], "dataset.csv")
        z.write(record["report_file"], "report.json")
        z.writestr("VERIFY.md", "Run: python -m veritas.cli verify-bundle <this file>.zip\n"
                   "Needs the Veritas source (same version) installed. Checks dataset, config, report and the signature.\n")
    return out


def verify_bundle(bundle_path: str | Path) -> dict:
    """check a proof zip without needing the registry"""
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(bundle_path) as z:
        required = {"record.json", "dataset.csv", "report.json"}
        if not required.issubset(z.namelist()) or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Invalid proof bundle members")
        for name in required:
            if z.getinfo(name).file_size > 50 * 1024 * 1024:
                raise ValueError("Proof member too large")
        record = json.loads(z.read("record.json"))
        (Path(tmp) / "dataset.csv").write_bytes(z.read("dataset.csv"))
        bundled_report_hash = sha256_bytes(z.read("report.json"))
        cfg = record["config"]
        run = run_experiment(Path(tmp) / "dataset.csv", cfg["fast_window"], cfg["slow_window"],
                             cfg["transaction_cost_bps"], cfg["annual_risk_free_rate"])
    checks = {f: run["hashes"][f] == record[f] for f in FIELDS}
    checks["bundled_report_hash"] = bundled_report_hash == record["report_hash"]
    checks["record_hash"] = compute_record_hash(record) == record.get("record_hash")
    checks["signature"] = bool(record.get("signature")) and verify_signature(
        record.get("public_key", ""), record["signature"], record.get("record_hash", ""))
    return {"experiment_id": record["id"], "verified": all(checks.values()), "checks": checks,
            "signer_public_key": record.get("public_key")}

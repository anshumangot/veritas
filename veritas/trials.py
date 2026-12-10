"""try ledger: logs every backtest so the number of tries is on record"""
from __future__ import annotations

import json

import numpy as np

from .config import PROJECT_ROOT, data_dir
from .integrity import canonical_json_hash, sha256_bytes, sha256_file, source_tree_hash
from .quant import backtest_ma, load_prices
from .registry import LocalRegistry
from .research import expected_max_normal


def _registry(path=None) -> LocalRegistry:
    return LocalRegistry(path or data_dir() / "trials.json")


def run_and_log(data_path, fast: int, slow: int, cost_bps: float = 5.0, registry_path=None) -> dict:
    """run one backtest and log it as a try"""
    report = backtest_ma(load_prices(str(data_path)), fast, slow, cost_bps)
    config = {"fast": fast, "slow": slow, "cost_bps": cost_bps}
    record = _registry(registry_path).register({
        "kind": "trial", "name": "TRIAL",
        "code_hash": source_tree_hash(PROJECT_ROOT / "veritas"),
        "dataset_hash": sha256_file(data_path),
        "config_hash": canonical_json_hash(config),
        "report_hash": sha256_bytes(json.dumps(report, sort_keys=True).encode()),
        "config": config, "metrics": {"sharpe_ratio": report["sharpe_ratio"]},
    })
    return {"report": report, "record_id": record["id"]}


def disclosure(data_path, registry_path=None) -> dict:
    """how many settings were tried, and the best sharpe after taking off the luck bonus"""
    reg = _registry(registry_path)
    dataset_hash = sha256_file(data_path)
    seen = {}                                        # same settings again isn't a new try
    for r in reg.list():
        if r.get("kind") == "trial" and r["dataset_hash"] == dataset_hash:
            seen[r["config_hash"]] = r["metrics"]["sharpe_ratio"]
    n = len(seen)
    out = {"tries": n, "chain_ok": reg.check_chain()["ok"], "best_sharpe": None,
           "sharpe_spread": None, "luck_bonus": None, "best_sharpe_after_haircut": None}
    if n == 0:
        return out
    best = max(seen.values())
    out["best_sharpe"] = round(best, 6)
    if n >= 2:                                       # need 2+ tries for a spread
        spread = float(np.std(list(seen.values()), ddof=1))
        bonus = spread * expected_max_normal(n)
        out.update(sharpe_spread=round(spread, 6), luck_bonus=round(bonus, 6),
                   best_sharpe_after_haircut=round(best - bonus, 6))
    return out


def log_run(data_path, run, registry_path=None):
    """Record a completed API run using the same settings identity as CLI trials."""
    cfg = run["config"]
    config = {"fast": cfg["fast_window"], "slow": cfg["slow_window"],
              "cost_bps": cfg["transaction_cost_bps"]}
    if cfg["annual_risk_free_rate"] != 0:
        config["risk_free_rate"] = cfg["annual_risk_free_rate"]
    return _registry(registry_path).register({
        "kind": "trial", "name": "TRIAL", **run["hashes"],
        "config_hash": canonical_json_hash(config), "config": config,
        "metrics": {"sharpe_ratio": run["report"]["sharpe_ratio"]}})

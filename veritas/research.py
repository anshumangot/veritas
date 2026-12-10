"""does reporting the best of many tries inflate a backtest? this runs that on simulated and real prices"""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np

from .config import PROJECT_ROOT, data_dir
from .integrity import canonical_json_hash, sha256_bytes, sha256_file, source_tree_hash
from .quant import load_prices
from .registry import FIELDS, LocalRegistry

TRADING_DAYS = 252
STUDY_NAME = "selection_bias_ma_crossover"


# ---------------------------------------------------------------- strategy maths

def _rolling_mean(prices: np.ndarray, window: int) -> np.ndarray:
    out = np.full(len(prices), np.nan)
    cs = np.concatenate(([0.0], np.cumsum(prices)))
    out[window - 1:] = (cs[window:] - cs[:-window]) / window
    return out


def ma_returns(prices: np.ndarray, fast: int, slow: int, cost_bps: float = 5.0) -> np.ndarray:
    """same logic as quant.backtest_ma, just faster"""
    if fast < 2 or slow <= fast:
        raise ValueError("Require 2 <= fast < slow")
    signal = (_rolling_mean(prices, fast) > _rolling_mean(prices, slow)).astype(float)
    position = np.concatenate(([0.0], signal[:-1]))
    asset = np.concatenate(([0.0], prices[1:] / prices[:-1] - 1.0))
    turnover = np.abs(np.diff(position, prepend=0.0))
    return position * asset - turnover * (cost_bps / 10_000.0)


def sharpe(returns: np.ndarray) -> float:
    if len(returns) < 2:
        return 0.0
    std = returns.std(ddof=1)
    return float(np.sqrt(TRADING_DAYS) * returns.mean() / std) if std > 0 else 0.0


def build_grid(fasts, slows) -> list[tuple[int, int]]:
    return [(f, s) for f in fasts for s in slows if f < s]


EULER_GAMMA = 0.5772156649015329


def expected_max_normal(n: int) -> float:
    """how much luck alone adds when you keep the best of n tries (bailey & lopez de prado)"""
    if n <= 1:
        return 0.0
    nd = NormalDist()
    return (1 - EULER_GAMMA) * nd.inv_cdf(1 - 1 / n) + EULER_GAMMA * nd.inv_cdf(1 - 1 / (n * math.e))


# ---------------------------------------------------------------- data

def simulate_paths(n_paths: int, n_days: int, seed: int, daily_vol: float, daily_drift: float) -> np.ndarray:
    """random walk, no edge"""
    rng = np.random.default_rng(seed)
    daily = rng.normal(daily_drift, daily_vol, size=(n_paths, n_days))
    return 100.0 * np.cumprod(1.0 + daily, axis=1)


def default_config(source: dict | None = None, n_values=None, perms_per_path: int = 5, seed: int = 42,
                   train_fraction: float = 0.6, cost_bps: float = 5.0) -> dict:
    """everything that defines a study. its hash is the config_hash"""
    source = source or {"type": "simulated", "paths": 200, "days": 1250, "seed": 7,
                        "daily_vol": 0.01, "daily_drift": 0.0}
    return {
        "study": STUDY_NAME,
        "source": source,
        "grid": {"fasts": [5, 10, 15, 20, 30, 40, 50], "slows": [20, 30, 40, 60, 80, 100, 150, 200]},
        "train_fraction": train_fraction,
        "transaction_cost_bps": cost_bps,
        "n_values": n_values or [1, 5, 10, 25, 40],
        "perms_per_path": perms_per_path,
        "selection_seed": seed,
    }


def csv_source(csv_path) -> dict:
    return {"type": "csv", "dataset_hash": sha256_file(csv_path)}


def windows_source(csv_paths, train_days: int = 1000, test_days: int = 500, step: int | None = None) -> dict:
    """cut real series into windows: choose on train_days, test on the next test_days"""
    return {"type": "csv_windows", "names": [Path(p).stem for p in csv_paths],
            "files": [sha256_file(p) for p in csv_paths], "train_days": train_days,
            "test_days": test_days, "step": step or (train_days + test_days)}


def load_matrix(config: dict, csv_path=None):
    src = config["source"]
    if src["type"] == "simulated":
        return simulate_paths(src["paths"], src["days"], src["seed"], src["daily_vol"], src["daily_drift"]), None
    if csv_path is None:
        raise ValueError("A CSV path is needed to run this study")
    if src["type"] == "csv":
        if sha256_file(csv_path) != src["dataset_hash"]:
            raise ValueError("This CSV is not the file the study was defined with")
        return load_prices(str(csv_path)).to_numpy(dtype=float)[None, :], None
    paths = list(csv_path)
    if len(paths) != len(src["files"]):
        raise ValueError("The number of CSV files does not match the study")
    size, rows, labels = src["train_days"] + src["test_days"], [], []
    for name, expected, path in zip(src["names"], src["files"], paths):
        if sha256_file(path) != expected:
            raise ValueError(f"{path} is not the file the study was defined with")
        series = load_prices(str(path))
        values = series.to_numpy(dtype=float)
        for start in range(0, len(values) - size + 1, src["step"]):
            rows.append(values[start:start + size])
            labels.append({"series": name, "start": str(series.index[start].date()),
                           "train_end": str(series.index[start + src["train_days"] - 1].date()),
                           "end": str(series.index[start + size - 1].date())})
    if not rows:
        raise ValueError(f"No window fits: each series needs at least {size} daily prices "
                         f"({src['train_days']} to choose a strategy plus {src['test_days']} to test it)")
    return np.array(rows), labels


# ---------------------------------------------------------------- the study

def _sharpe_matrices(matrix: np.ndarray, combos, split: int, cost_bps: float):
    train = np.zeros((matrix.shape[0], len(combos)))
    test = np.zeros_like(train)
    train_ret = np.zeros_like(train)   # yearly return in %
    test_ret = np.zeros_like(train)
    for i, prices in enumerate(matrix):
        for j, (fast, slow) in enumerate(combos):
            rets = ma_returns(prices, fast, slow, cost_bps)
            train[i, j] = sharpe(rets[slow - 1:split])   # skip warm-up
            test[i, j] = sharpe(rets[split:])            # indicators can use earlier history
            train_ret[i, j] = rets[slow - 1:split].mean() * TRADING_DAYS * 100
            test_ret[i, j] = rets[split:].mean() * TRADING_DAYS * 100
    return train, test, train_ret, test_ret


def run_study(config: dict, csv_path=None) -> dict:
    """best of n tries on the first part, then check it on the part it never saw"""
    grid = config["grid"]
    combos = build_grid(grid["fasts"], grid["slows"])
    n_values = sorted({n for n in config["n_values"] if 1 <= n <= len(combos)})
    matrix, labels = load_matrix(config, csv_path)
    src = config["source"]
    split = src["train_days"] if src["type"] == "csv_windows" else int(matrix.shape[1] * config["train_fraction"])
    train, test, train_ret, test_ret = _sharpe_matrices(matrix, combos, split, config["transaction_cost_bps"])
    spread = float(train.std(axis=1, ddof=1).mean())   # how much sharpe varies across the menu
    rng = np.random.default_rng(config["selection_seed"])
    paths, perms = train.shape[0], config["perms_per_path"]
    reported = {n: np.zeros((paths, perms)) for n in n_values}
    oos = {n: np.zeros((paths, perms)) for n in n_values}
    rep_ret = {n: np.zeros((paths, perms)) for n in n_values}
    oos_ret = {n: np.zeros((paths, perms)) for n in n_values}
    for i in range(paths):
        for k in range(perms):
            order = rng.permutation(len(combos))    # order this researcher tries ideas in
            t, s = train[i, order], test[i, order]
            tr, sr = train_ret[i, order], test_ret[i, order]
            for n in n_values:
                best = int(np.argmax(t[:n]))        # best of the first n
                reported[n][i, k], oos[n][i, k] = t[best], s[best]
                rep_ret[n][i, k], oos_ret[n][i, k] = tr[best], sr[best]
    rows = []
    for n in n_values:
        gap = (reported[n] - oos[n]).mean(axis=1)    # one number per path
        ret_gap = (rep_ret[n] - oos_ret[n]).mean(axis=1)
        rows.append({
            "tries": n,
            "reported_sharpe": round(float(reported[n].mean()), 8),
            "out_of_sample_sharpe": round(float(oos[n].mean()), 8),
            "inflation": round(float(gap.mean()), 8),
            "inflation_std_error": round(float(gap.std(ddof=1) / np.sqrt(paths)), 8) if paths > 1 else None,
            "share_reported_sharpe_ge_1": round(float((reported[n] >= 1).mean()), 8),
            "share_out_of_sample_sharpe_ge_1": round(float((oos[n] >= 1).mean()), 8),
            "reported_yearly_return_pct": round(float(rep_ret[n].mean()), 8),
            "out_of_sample_yearly_return_pct": round(float(oos_ret[n].mean()), 8),
            "textbook_inflation": round(spread * expected_max_normal(n), 8),
            "return_gap_pct_points": round(float(ret_gap.mean()), 8),
            "return_gap_std_error": round(float(ret_gap.std(ddof=1) / np.sqrt(paths)), 8) if paths > 1 else None,
        })
    report = {"combinations_available": len(combos), "paths": int(paths), "days_per_path": int(matrix.shape[1]),
              "train_days": int(split), "test_days": int(matrix.shape[1] - split),
              "sharpe_spread_across_menu": round(spread, 8), "rows": rows}
    if labels:
        report["cases"] = _cases(labels, reported[n_values[-1]], oos[n_values[-1]], n_values[-1])
    return report


def _cases(labels, reported, oos, tries: int) -> list:
    gaps = (reported - oos).mean(axis=1)
    order = np.argsort(gaps)
    picks = [("largest gap", order[-1]), ("typical gap", order[len(order) // 2]), ("smallest gap", order[0])]
    return [{"label": name, "tries": tries, **labels[i],
             "promised_sharpe": round(float(reported[i].mean()), 4),
             "delivered_sharpe": round(float(oos[i].mean()), 4)} for name, i in picks]


# ---------------------------------------------------------------- hypothetical situation

def pitch_scenario(report: dict, hidden_tries: int = 25, capital: float = 10_000_000.0) -> dict:
    """the fund pitch in money terms. an illustration, not a forecast"""
    rows = {r["tries"]: r for r in report["rows"]}
    if 1 not in rows or hidden_tries not in rows:
        raise ValueError(f"The study must include 1 and {hidden_tries} tries")

    def case(row: dict) -> dict:
        promised = row["reported_yearly_return_pct"]
        delivered = row["out_of_sample_yearly_return_pct"]
        return {
            "tries": row["tries"],
            "promised_yearly_return_pct": round(promised, 4),
            "delivered_yearly_return_pct": round(delivered, 4),
            "shortfall_pct_points": round(row["return_gap_pct_points"], 4),
            "shortfall_std_error": None if row["return_gap_std_error"] is None else round(row["return_gap_std_error"], 4),
            "shortfall_per_year_money": round(capital * row["return_gap_pct_points"] / 100.0, 2),
        }

    return {"capital": capital, "plan_fixed_in_advance": case(rows[1]), "best_of_many_tries": case(rows[hidden_tries])}


# ---------------------------------------------------------------- market for lemons

def lemons_market(honest_true_sharpe: float, running_cost: float, selector_share: float) -> dict:
    """toy model, the inputs are assumptions not findings"""
    if not 0 <= selector_share <= 1:
        raise ValueError("selector_share must be between 0 and 1")
    pooled = (1 - selector_share) * honest_true_sharpe
    breakeven = 1 - running_cost / honest_true_sharpe if honest_true_sharpe > 0 else 0.0
    return {"pooled_value_without_verification": round(pooled, 6),
            "honest_stays_without_verification": pooled >= running_cost,
            "honest_value_with_verification": honest_true_sharpe,
            "honest_stays_with_verification": honest_true_sharpe >= running_cost,
            "selector_share_where_honest_leave": round(max(0.0, breakeven), 6)}


# ---------------------------------------------------------------- fingerprints and registry

def report_bytes(report: dict) -> bytes:
    return json.dumps(report, indent=2, sort_keys=True).encode("utf-8")


def _dataset_hash(config: dict) -> str:
    src = config["source"]
    if src["type"] == "csv":
        return src["dataset_hash"]
    return canonical_json_hash(src["files"]) if src["type"] == "csv_windows" else canonical_json_hash(src)


def compute_hashes(config: dict, report: dict) -> dict:
    return {
        "code_hash": source_tree_hash(PROJECT_ROOT / "veritas"),
        "dataset_hash": _dataset_hash(config),
        "config_hash": canonical_json_hash(config),
        "report_hash": sha256_bytes(report_bytes(report)),
    }


def register_study(config: dict, report: dict, csv_path=None, registry_path=None) -> dict:
    hashes = compute_hashes(config, report)
    reports = data_dir() / "reports"
    reports.mkdir(exist_ok=True)
    report_file = reports / f"{hashes['report_hash'][:16]}.json"
    report_file.write_bytes(report_bytes(report))
    record = {"kind": "study", "name": "SELECTION_BIAS_STUDY", **hashes, "config": config,
              "summary": report["rows"], "report_file": str(report_file)}
    if csv_path is not None:
        import shutil
        folder = data_dir() / "datasets"
        folder.mkdir(exist_ok=True)
        many = config["source"]["type"] == "csv_windows"
        saved = []
        for path in (list(csv_path) if many else [csv_path]):
            archived = folder / f"{sha256_file(path)[:16]}.csv"   # named by its own hash
            if not archived.exists():
                shutil.copyfile(path, archived)
            saved.append(str(archived))
        record["dataset_files" if many else "dataset_file"] = saved if many else saved[0]
    return LocalRegistry(registry_path).register(record)


def verify_study(study_id: int, registry_path=None, data_path=None) -> dict:
    """rerun the study and compare all four hashes plus the chain"""
    reg = LocalRegistry(registry_path)
    record = reg.get(study_id)
    if record is None or record.get("kind") != "study":
        raise ValueError(f"#{study_id} is not a registered study")
    csv_path = data_path or record.get("dataset_files") or record.get("dataset_file")
    report = run_study(record["config"], csv_path)
    fresh = compute_hashes(record["config"], report)
    checks = {f: fresh[f] == record[f] for f in FIELDS}
    checks["chain_ok"] = reg.check_chain()["ok"]
    return {"study_id": study_id, "verified": all(checks.values()), "checks": checks}

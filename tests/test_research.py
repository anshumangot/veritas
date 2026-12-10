import json
import numpy as np
import pytest

from veritas import research
from veritas.config import data_dir
from veritas.quant import backtest_ma, load_prices
from veritas.registry import LocalRegistry


def small_config(**kw):
    """A fast study: few paths, small menu."""
    cfg = research.default_config(
        source={"type": "simulated", "paths": 60, "days": 900, "seed": 3, "daily_vol": 0.01, "daily_drift": 0.0},
        n_values=[1, 5, 10], perms_per_path=3, **kw)
    cfg["grid"] = {"fasts": [5, 10, 20], "slows": [30, 60, 100, 150]}
    return cfg


def test_fast_sharpe_matches_main_backtest(sample_csv):
    """The study's own maths must agree with the real backtest engine."""
    prices = load_prices(str(sample_csv))
    arr = prices.to_numpy(dtype=float)
    for fast, slow in [(5, 20), (20, 50), (10, 100)]:
        mine = research.sharpe(research.ma_returns(arr, fast, slow, 5.0)[slow - 1:])
        theirs = backtest_ma(prices, fast, slow, 5.0)["sharpe_ratio"]
        assert mine == pytest.approx(theirs, abs=1e-8)


def test_simulation_is_repeatable():
    a = research.simulate_paths(5, 100, 1, 0.01, 0.0)
    b = research.simulate_paths(5, 100, 1, 0.01, 0.0)
    c = research.simulate_paths(5, 100, 2, 0.01, 0.0)
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_hidden_tries_inflate_but_do_not_help_out_of_sample():
    rows = {r["tries"]: r for r in research.run_study(small_config())["rows"]}
    assert rows[10]["reported_sharpe"] > rows[1]["reported_sharpe"] + 0.2   # best-of-many looks better
    assert rows[10]["inflation"] > rows[1]["inflation"]                     # and the gap grows with tries
    assert abs(rows[10]["out_of_sample_sharpe"]) < 0.3                      # but there is no real edge


def test_scenario_shows_larger_shortfall_with_hidden_tries():
    report = research.run_study(small_config())
    sc = research.pitch_scenario(report, hidden_tries=10, capital=1_000_000)
    assert sc["best_of_many_tries"]["shortfall_pct_points"] > sc["plan_fixed_in_advance"]["shortfall_pct_points"]
    assert sc["best_of_many_tries"]["shortfall_per_year_money"] > 0
    with pytest.raises(ValueError):
        research.pitch_scenario(report, hidden_tries=11)


def test_register_and_verify_study():
    cfg = small_config()
    rec = research.register_study(cfg, research.run_study(cfg))
    assert rec["kind"] == "study"
    out = research.verify_study(rec["id"])
    assert out["verified"] and all(out["checks"].values())


def test_changed_report_or_registry_is_caught():
    cfg = small_config()
    rec = research.register_study(cfg, research.run_study(cfg))
    # a quiet edit of the stored record breaks the chain and the signature
    path = data_dir() / "registry.json"
    records = json.loads(path.read_text())
    records[0]["summary"][0]["inflation"] = 9.99
    path.write_text(json.dumps(records))
    out = research.verify_study(rec["id"])
    assert not out["verified"] and not out["checks"]["chain_ok"]


def test_study_on_real_csv_is_tied_to_the_exact_file(sample_csv, tmp_path):
    cfg = research.default_config(source=research.csv_source(sample_csv), perms_per_path=20)
    cfg["grid"] = {"fasts": [5, 10], "slows": [30, 60]}
    cfg["n_values"] = [1, 3]
    rec = research.register_study(cfg, research.run_study(cfg, sample_csv), sample_csv)
    assert research.verify_study(rec["id"])["verified"]
    other = tmp_path / "other.csv"
    other.write_text(sample_csv.read_text().replace("100", "101", 1))
    with pytest.raises(ValueError):
        research.run_study(cfg, other)


# ---------------------------------------------------------------- real-data windows, textbook check, lemons

def make_series(tmp_path, name, n=2400, seed=1, drift=0.0003):
    """A small price file standing in for a real series."""
    import pandas as pd
    rng = np.random.default_rng(seed)
    prices = 100 * np.cumprod(1 + rng.normal(drift, 0.01, n))
    path = tmp_path / f"{name}.csv"
    pd.DataFrame({"date": pd.bdate_range("2000-01-03", periods=n).strftime("%Y-%m-%d"), "close": prices}).to_csv(path, index=False)
    return path


def window_config(files):
    cfg = research.default_config(source=research.windows_source(files, 500, 250), perms_per_path=4)
    cfg["grid"] = {"fasts": [5, 10, 20], "slows": [30, 60, 100, 150]}
    cfg["n_values"] = [1, 5, 10]
    return cfg


def test_windows_do_not_overlap_and_are_labelled(tmp_path):
    files = [make_series(tmp_path, "a", seed=1), make_series(tmp_path, "b", seed=2)]
    cfg = window_config(files)
    matrix, labels = research.load_matrix(cfg, files)
    assert matrix.shape == (6, 750)                      # 2400 days -> 3 windows of 750 per file
    assert [l["series"] for l in labels] == ["a"] * 3 + ["b"] * 3
    assert labels[0]["end"] < labels[1]["start"]          # windows of one series never overlap


def test_window_study_has_cases_and_textbook_column(tmp_path):
    files = [make_series(tmp_path, "a", seed=1), make_series(tmp_path, "b", seed=2)]
    report = research.run_study(window_config(files), files)
    assert [c["label"] for c in report["cases"]] == ["largest gap", "typical gap", "smallest gap"]
    assert report["cases"][0]["promised_sharpe"] - report["cases"][0]["delivered_sharpe"] >= \
        report["cases"][2]["promised_sharpe"] - report["cases"][2]["delivered_sharpe"]
    rows = {r["tries"]: r for r in report["rows"]}
    assert rows[1]["textbook_inflation"] == 0.0 and rows[10]["textbook_inflation"] > rows[5]["textbook_inflation"] > 0


def test_window_study_registers_and_verifies_and_rejects_wrong_file(tmp_path):
    files = [make_series(tmp_path, "a", seed=1), make_series(tmp_path, "b", seed=2)]
    cfg = window_config(files)
    rec = research.register_study(cfg, research.run_study(cfg, files), files)
    assert len(rec["dataset_files"]) == 2
    assert research.verify_study(rec["id"])["verified"]
    impostor = make_series(tmp_path, "c", seed=99)
    with pytest.raises(ValueError):
        research.run_study(cfg, [files[0], impostor])


def test_expected_max_normal_matches_known_values():
    assert research.expected_max_normal(1) == 0.0
    assert research.expected_max_normal(2) == pytest.approx(0.5642, abs=0.05)    # true value 1/sqrt(pi)
    assert research.expected_max_normal(10) == pytest.approx(1.5388, abs=0.05)   # true value for n = 10
    assert research.expected_max_normal(100) > research.expected_max_normal(10)


def test_lemons_market_logic():
    m = research.lemons_market(honest_true_sharpe=0.5, running_cost=0.3, selector_share=0.5)
    assert not m["honest_stays_without_verification"] and m["honest_stays_with_verification"]
    assert m["selector_share_where_honest_leave"] == pytest.approx(0.4)
    assert research.lemons_market(0.5, 0.3, 0.2)["honest_stays_without_verification"]
    with pytest.raises(ValueError):
        research.lemons_market(0.5, 0.3, 1.5)


# ---------------------------------------------------------------- study records must not crash the experiment tools

def _registered_study():
    cfg = small_config()
    return research.register_study(cfg, research.run_study(cfg))


def test_experiment_tools_give_clear_errors_for_study_records():
    from veritas import service
    rec = _registered_study()
    for call in (lambda: service.verify_experiment(rec["id"]),
                 lambda: service.export_bundle(rec["id"], "x.zip"),
                 lambda: service.anchor_experiment(rec["id"])):
        with pytest.raises(ValueError) as err:
            call()
        assert "stud" in str(err.value).lower()


def test_api_bundle_answers_400_for_plans_and_studies_not_500(sample_csv):
    from fastapi.testclient import TestClient
    from veritas import service
    from veritas.api import app
    study = _registered_study()
    plan = service.preregister(sample_csv, 5, 30)
    client = TestClient(app)
    assert client.get(f"/api/experiments/{study['id']}/bundle").status_code == 400
    assert client.get(f"/api/experiments/{plan['id']}/bundle").status_code == 400
    assert client.get("/api/experiments/999/bundle").status_code == 404


def test_data_too_short_for_any_window_gives_a_clear_error(tmp_path):
    short = make_series(tmp_path, "short", n=400)
    cfg = window_config([short])
    with pytest.raises(ValueError) as err:
        research.run_study(cfg, [short])
    assert "No window fits" in str(err.value)

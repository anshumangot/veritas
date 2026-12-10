import json

from veritas import trials
from veritas.config import data_dir


def test_ledger_counts_distinct_settings_only(sample_csv):
    trials.run_and_log(sample_csv, 5, 30)
    trials.run_and_log(sample_csv, 5, 30)           # same settings again is not a new try
    trials.run_and_log(sample_csv, 10, 50)
    assert trials.disclosure(sample_csv)["tries"] == 2


def test_haircut_lowers_the_best_sharpe(sample_csv):
    for fast, slow in [(5, 20), (10, 40), (20, 60), (10, 100), (30, 120)]:
        trials.run_and_log(sample_csv, fast, slow)
    d = trials.disclosure(sample_csv)
    assert d["tries"] == 5 and d["luck_bonus"] > 0
    assert d["best_sharpe_after_haircut"] < d["best_sharpe"]


def test_one_try_has_no_haircut_and_no_tries_is_empty(sample_csv):
    assert trials.disclosure(sample_csv)["tries"] == 0
    trials.run_and_log(sample_csv, 5, 30)
    d = trials.disclosure(sample_csv)
    assert d["tries"] == 1 and d["best_sharpe_after_haircut"] is None


def test_editing_the_ledger_is_caught(sample_csv):
    trials.run_and_log(sample_csv, 5, 30)
    trials.run_and_log(sample_csv, 10, 50)
    path = data_dir() / "trials.json"
    records = json.loads(path.read_text())
    records[0]["metrics"]["sharpe_ratio"] = 9.99     # quietly improve the first result
    path.write_text(json.dumps(records))
    assert trials.disclosure(sample_csv)["chain_ok"] is False

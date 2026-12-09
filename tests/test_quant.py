import pandas as pd
import pytest

from veritas.integrity import canonical_json_hash, sha256_bytes
from veritas.quant import backtest_ma, load_prices, max_drawdown


def test_hash_is_deterministic():
    assert canonical_json_hash({"a": 1, "b": 2}) == canonical_json_hash({"b": 2, "a": 1})
    assert sha256_bytes(b"hello") == sha256_bytes(b"hello")


def test_backtest_returns_metrics():
    idx = pd.bdate_range("2020-01-01", periods=160)
    prices = pd.Series([100 + i * 0.2 for i in range(160)], index=idx)
    result = backtest_ma(prices, fast=5, slow=15)
    assert "sharpe_ratio" in result
    assert result["observations"] > 0
    assert result["final_equity"] > 0
    assert len(result["equity_curve"]) == result["observations"]


def test_invalid_windows_rejected():
    idx = pd.bdate_range("2020-01-01", periods=100)
    prices = pd.Series(range(100, 200), index=idx, dtype=float)
    with pytest.raises(ValueError):
        backtest_ma(prices, fast=20, slow=10)


def test_no_lookahead_signal_is_delayed():
    # Prices flat, then one huge jump: the strategy cannot capture the jump day itself.
    idx = pd.bdate_range("2020-01-01", periods=60)
    prices = pd.Series([100.0] * 50 + [200.0] + [200.0] * 9, index=idx)
    res = backtest_ma(prices, fast=2, slow=5, transaction_cost_bps=0)
    assert res["total_return"] < 0.01  # buy-and-hold made +100%


def test_max_drawdown_counts_loss_from_start():
    # First return is a loss: drawdown must be measured from the initial 1.0
    assert max_drawdown(pd.Series([0.9, 0.95])) == pytest.approx(-0.10)


def test_load_prices_validation(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("date,price_x\n2024-01-01,1\n")
    with pytest.raises(ValueError):
        load_prices(str(bad))
    neg = tmp_path / "neg.csv"
    neg.write_text("date,close\n2024-01-01,1\n2024-01-02,-2\n2024-01-03,3\n")
    with pytest.raises(ValueError):
        load_prices(str(neg))
    ok = tmp_path / "ok.csv"
    ok.write_text("Date,Adj Close\n2024-01-03,3\n2024-01-01,1\n2024-01-02,2\n")
    assert list(load_prices(str(ok))) == [1.0, 2.0, 3.0]

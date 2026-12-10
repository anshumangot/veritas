"""moving average backtest and the metrics"""
from __future__ import annotations
import numpy as np
import pandas as pd

PRICE_ALIASES = ("close", "adj close", "adj_close", "adjclose", "adjusted close", "price")


def load_prices(path: str) -> pd.Series:
    """read the csv, sort by date, reject bad prices"""
    df = pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    price_col = next((c for c in PRICE_ALIASES if c in df.columns), None)
    if "date" not in df.columns or price_col is None:
        raise ValueError("CSV must contain a 'date' column and a 'close' column")
    try:
        df["date"] = pd.to_datetime(df["date"], errors="raise")
        df[price_col] = pd.to_numeric(df[price_col], errors="raise")
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Could not parse dates/prices: {exc}") from exc
    df = df.dropna(subset=["date", price_col]).sort_values("date")
    df = df.drop_duplicates("date", keep="last").set_index("date")
    prices = df[price_col].astype(float)
    if len(prices) < 3:
        raise ValueError("Need at least 3 valid rows")
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("Prices must be finite and strictly positive")
    return prices


def max_drawdown(equity: pd.Series) -> float:
    curve = pd.concat([pd.Series([1.0]), equity.reset_index(drop=True)], ignore_index=True)
    return float((curve / curve.cummax() - 1.0).min())


def _r(x: float) -> float:
    """round so the report hash is the same on every machine"""
    return round(float(x), 10)


def validate_parameters(prices, fast, slow, transaction_cost_bps, annual_risk_free_rate):
    if fast < 2 or slow <= fast:
        raise ValueError("Require 2 <= fast < slow")
    if not np.isfinite(transaction_cost_bps) or not 0 <= transaction_cost_bps < 10000:
        raise ValueError("Transaction costs must be finite and in [0, 10000) bps")
    if not np.isfinite(annual_risk_free_rate) or annual_risk_free_rate <= -1:
        raise ValueError("Risk-free rate must be finite and greater than -1")
    if len(prices) <= slow + 2:
        raise ValueError(f"Need more than slow + 2 ({slow + 2}) price observations")


def backtest_ma(
    prices: pd.Series,
    fast: int = 20,
    slow: int = 50,
    transaction_cost_bps: float = 5.0,
    annual_risk_free_rate: float = 0.0,
) -> dict:
    """long when fast MA is above slow MA, otherwise cash. the signal is shifted a day so there's no peeking."""
    validate_parameters(prices, fast, slow, transaction_cost_bps, annual_risk_free_rate)

    frame = pd.DataFrame({"price": prices.astype(float)})
    frame["fast_ma"] = frame["price"].rolling(fast).mean()
    frame["slow_ma"] = frame["price"].rolling(slow).mean()
    frame["signal"] = (frame["fast_ma"] > frame["slow_ma"]).astype(float)   # 1 = hold, 0 = cash
    # shift a day: today's signal can only trade tomorrow, otherwise we're peeking
    frame["position"] = frame["signal"].shift(1).fillna(0.0)
    frame["asset_return"] = frame["price"].pct_change().fillna(0.0)
    frame["turnover"] = frame["position"].diff().abs().fillna(frame["position"].abs())
    cost = transaction_cost_bps / 10_000.0   # bps -> fraction
    frame["strategy_return"] = frame["position"] * frame["asset_return"] - frame["turnover"] * cost
    frame = frame.dropna()   # drop the warm-up days
    if frame.empty:
        raise ValueError("No valid backtest observations")

    returns = frame["strategy_return"]
    equity = (1.0 + returns).cumprod()
    buy_hold = (1.0 + frame["asset_return"]).cumprod()
    n = len(returns)
    years = n / 252.0
    final = float(equity.iloc[-1])
    std = float(returns.std(ddof=1)) if n > 1 else 0.0
    daily_rf = (1.0 + annual_risk_free_rate) ** (1.0 / 252.0) - 1.0   # annual -> daily
    sharpe = float(np.sqrt(252) * (returns - daily_rf).mean() / std) if std > 0 else 0.0
    return {
        "observations": int(n),
        "start": frame.index.min().date().isoformat(),
        "end": frame.index.max().date().isoformat(),
        "total_return": _r(final - 1.0),
        "annualized_return": _r(final ** (1.0 / years) - 1.0) if final > 0 else -1.0,
        "annualized_volatility": _r(std * np.sqrt(252)),
        "sharpe_ratio": _r(sharpe),
        "max_drawdown": _r(max_drawdown(equity)),
        "historical_var_95_daily": _r(np.quantile(returns, 0.05)),
        "final_equity": _r(final),
        "buy_hold_total_return": _r(buy_hold.iloc[-1] - 1.0),
        "trades": int(round(frame["turnover"].sum())),
        "equity_curve": [
            {"date": idx.date().isoformat(), "equity": _r(e), "buy_hold": _r(b)}
            for idx, e, b in zip(frame.index, equity, buy_hold)
        ],
    }

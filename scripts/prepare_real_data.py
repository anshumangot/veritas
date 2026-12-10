"""Download real daily prices and write them as date,close CSVs into real_data/.

Sources (public GitHub mirrors of official series):
  Brent crude, USD per barrel      github.com/datasets/oil-prices   (U.S. EIA)
  Currencies, units per US dollar  github.com/datasets/exchange-rates (U.S. Federal Reserve H.10)

The CSVs shipped with the project were made with this script. Re-running it later may give slightly
different files (the sources update), which changes their hashes, and that is the point of hashing them.
"""
import io
import sys
import urllib.request
from pathlib import Path

import pandas as pd

BASE = "https://raw.githubusercontent.com/datasets"
OUT = Path(__file__).resolve().parents[1] / "real_data"
CURRENCIES = {"India": "usd_inr", "Japan": "usd_jpy", "United Kingdom": "usd_gbp", "Canada": "usd_cad",
              "Switzerland": "usd_chf", "Australia": "usd_aud", "Sweden": "usd_sek", "Norway": "usd_nok",
              "New Zealand": "usd_nzd", "South Africa": "usd_zar"}


def fetch(path: str) -> pd.DataFrame:
    with urllib.request.urlopen(f"{BASE}/{path}", timeout=60) as r:
        return pd.read_csv(io.BytesIO(r.read()))


def save(name: str, dates, values) -> None:
    df = pd.DataFrame({"date": pd.to_datetime(pd.Series(list(dates))).dt.strftime("%Y-%m-%d"), "close": list(values)})
    df = df.dropna()
    df = df[df["close"] > 0].drop_duplicates("date").sort_values("date")
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"{name:10s} {len(df):6d} rows  {df['date'].iloc[0]} to {df['date'].iloc[-1]}")


def main() -> int:
    OUT.mkdir(exist_ok=True)
    brent = fetch("oil-prices/main/data/brent-daily.csv")
    save("brent", brent["Date"], brent["Price"])
    fx = fetch("exchange-rates/main/data/daily.csv")
    fx.columns = ["date", "country", "rate"]
    for country, name in CURRENCIES.items():
        part = fx[fx["country"] == country]
        save(name, part["date"], part["rate"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

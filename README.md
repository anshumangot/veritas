# Veritas

A small tool I built to check that a trading backtest wasn't quietly changed after the fact.

![screenshot](docs/screenshot.png)

## Why I made this

[Write 2-3 sentences in your own words: what got you interested in this? A course, a project you saw, a problem you ran into with backtests?]

Backtests are easy to fudge, even by accident. Tweak a window, drop a few rows, rerun until it looks good. I wanted a way to
lock a result in so anyone can rerun it later and see if it still matches.

## What it does

- takes a CSV of prices (`date`, `close`) and runs a moving-average crossover backtest (long or cash)
- reports return, volatility, Sharpe, max drawdown, 1-day VaR, and plots it against buy-and-hold
- hashes the code, the data, the settings and the report with SHA-256
- saves those hashes in a registry where each entry is linked to the one before it and signed
- can recompute everything later and tell you if anything changed
- exports a zip "proof" that someone else can check on their own machine

There's a web page, a REST API and a command line. The Solidity contract in `blockchain/` is a separate experiment and isn't hooked up to the Python side yet.

This is a learning project. It is not investment advice, and the sample data is made up.

## Running it

Python 3.10+.

```bash
git clone <your-repo-url> veritas
cd veritas
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
uvicorn veritas.api:app --reload
```

Open http://127.0.0.1:8000, run a backtest, register it, then hit Verify.

Command line version:

```bash
python scripts/generate_sample_data.py
python -m veritas.cli register --data data/sample_prices.csv --fast 20 --slow 50
python -m veritas.cli verify --id 1
python -m veritas.cli integrity
python -m veritas.cli export --id 1 --out proof.zip
python -m veritas.cli verify-bundle proof.zip
```

Your CSV needs a `date` column and a `close` column (`adj close` and `price` also work). Max 5 MB.

## How the checking works

Each experiment gets four hashes: code, dataset, config, report. Verify reruns the experiment from the saved dataset and compares all four.

On top of that, every registry entry stores the hash of the previous entry and an Ed25519 signature. If someone edits or deletes
an old entry, the chain breaks and the page says so.

It can't be perfect. If someone has both the signing key (`data/signing_key.hex`) and the registry file, they can rebuild the
whole chain. The way around that is to post the latest chain head somewhere you can't edit later, like a public post or a git commit.
Also, matching hashes only show that nothing changed. They don't show the data was honest.

More detail on the code is in [docs/GUIDE.md](docs/GUIDE.md).

## Layout

```
veritas/     backtest, hashing, registry, signing, API, CLI, web page
tests/       pytest tests
blockchain/  Hardhat project and the contract
scripts/     sample data generator
docs/        guide and screenshot
```

## Known limits

- one asset, one strategy
- floating point results can differ slightly between library versions, which changes the report hash, so pin versions if you need exact matches
- the registry is a JSON file, so it's fine for one person and not for many users at once
- web3 hookup is still to do

## Putting it on GitHub

Make an empty repo on github.com (don't add a README or license there), then:

```bash
git remote add origin https://github.com/<you>/veritas.git
git push -u origin main
```

Don't commit `data/` or your signing key. Both are already in `.gitignore`.

To host a demo you need somewhere that runs Python (Render, Railway and similar). GitHub Pages won't work.
Start command: `uvicorn veritas.api:app --host 0.0.0.0 --port $PORT`

## License

MIT

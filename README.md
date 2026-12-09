# Veritas

**Backtest it. Fingerprint it. Prove it.**

Veritas runs a transparent moving-average crossover backtest and produces four SHA-256 fingerprints
(code, dataset, config, report). Anyone can later **recompute** them to prove an experiment is exactly
what was registered. A Solidity contract is included for anchoring the same fingerprints on an EVM chain.

![Veritas UI](docs/screenshot.png)

> **Educational prototype, not investment advice.** Historical backtests do not predict future results.
> Hash matching proves *artifact identity*, not that the data is truthful or the strategy is sound.

## Features
- Web UI: upload a CSV (or use built-in synthetic data), set parameters, see metrics, equity curve vs. buy & hold, and fingerprints
- Metrics: total/annualized return, volatility, Sharpe, max drawdown, 1-day historical VaR (95%), trades
- No look-ahead: signals formed at close *t* trade on *t → t+1*; transaction costs on every position change
- Registry with **real verification**: re-runs the stored experiment from the archived dataset and compares all four hashes
- REST API (OpenAPI docs at `/docs`) and a CLI
- Hardhat project with the `ExperimentRegistry` smart contract and tests

## Quick start

Requires Python 3.10+.

```bash
git clone <your-repo-url> veritas && cd veritas
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

uvicorn veritas.api:app --reload
```

Open <http://127.0.0.1:8000>. Click **Run backtest**, then **Register fingerprints**, then **Verify** in the registry table.

### CLI

```bash
python scripts/generate_sample_data.py                              # writes data/sample_prices.csv
python -m veritas.cli backtest --data data/sample_prices.csv --fast 20 --slow 50
python -m veritas.cli register --data data/sample_prices.csv --fast 20 --slow 50
python -m veritas.cli list
python -m veritas.cli verify --id 1                                 # exit code 0 = verified, 1 = mismatch
```

### Tests

```bash
python -m pytest -q
```

## Input data

CSV with a `date` column and a `close` column (`adj close` / `price` also accepted; names are case-insensitive):

```csv
date,close
2024-01-01,100
2024-01-02,101.2
```

Max upload size is 5 MB. Use properly licensed, point-in-time-clean data for serious research and watch out for look-ahead and survivorship bias.

## How verification works

| Hash | What is hashed |
|------|----------------|
| `code_hash` | Normalised bytes of every `.py` file in `veritas/` |
| `dataset_hash` | Exact bytes of the CSV |
| `config_hash` | Canonical JSON of strategy parameters |
| `report_hash` | Exact bytes of the JSON report (floats rounded to 10 d.p. for cross-platform stability) |

`verify` re-runs the experiment from the archived dataset and recomputes all four. Edit the source after
registering and `code_hash` will (correctly) stop matching; tamper with the data and `dataset_hash` and
`report_hash` fail. Different CPU/library versions can in rare cases change the last floating-point bits;
pin dependency versions for strict reproducibility.

## API

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/run` | Backtest only (multipart: optional `file`, `fast`, `slow`, `cost_bps`, `risk_free_rate`) |
| `POST` | `/api/register` | Backtest, archive, and register |
| `GET` | `/experiments` | List registered experiments |
| `GET` | `/experiments/{id}` | Fetch one record |
| `POST` | `/experiments` | Register externally computed hashes |
| `POST` | `/experiments/{id}/verify` | Compare supplied hashes with registered ones |
| `POST` | `/api/experiments/{id}/recompute` | Recompute everything and compare |
| `GET` | `/health` | Health check |

## Smart contract

`blockchain/contracts/ExperimentRegistry.sol` stores the four hashes, researcher address, timestamp and version.

```bash
cd blockchain
npm install
cp .env.example .env
npx hardhat test
npx hardhat node                                  # terminal 1
npx hardhat run scripts/deploy.js --network localhost   # terminal 2
```

Never commit `.env` or private keys. The Python app currently uses the local JSON registry
(`data/registry.json`); wiring it to the deployed contract (e.g. via web3.py) is a planned next step.

## Project layout

```
veritas/          Python package: quant engine, hashing, registry, service, API, CLI, static UI
tests/            pytest suite (engine, service, API)
blockchain/       Hardhat project + Solidity contract
scripts/          sample data generator
```

## Limitations and roadmap
- Single-asset long/cash strategy; synthetic sample data only tests the pipeline
- Sharpe uses daily observations and a configurable annual risk-free rate; VaR is historical 1-day 95%
- Roadmap: web3 bridge, walk-forward validation, multi-asset support, Merkle batching, containerised reproducibility

## License
MIT

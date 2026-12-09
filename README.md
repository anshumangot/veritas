# Veritas

**Backtest it. Fingerprint it. Prove it.**

Veritas runs a transparent moving-average crossover backtest and produces four SHA-256 fingerprints
(code, dataset, config, report). Anyone can later **recompute** them to prove an experiment is exactly
what was registered. A Solidity contract is included for anchoring the same fingerprints on an EVM chain.

![Veritas UI](docs/screenshot.png)

> **Educational prototype, not investment advice.** Historical backtests do not predict future results.
> Hash matching proves *artifact identity*, not that the data is truthful or the strategy is sound.

Full walkthrough of the project, the code and usage: **[docs/GUIDE.md](docs/GUIDE.md)**.

## Features
- Web UI: upload a CSV (or use built-in synthetic data), set parameters, see metrics, equity curve vs. buy & hold, and fingerprints
- Metrics: total/annualized return, volatility, Sharpe, max drawdown, 1-day historical VaR (95%), trades
- No look-ahead: signals formed at close *t* trade on *t → t+1*; transaction costs on every position change
- Registry with **real verification**: re-runs the stored experiment from the archived dataset and compares all four hashes
- **Tamper-evident**: hash-chained, Ed25519-signed records plus downloadable offline proof bundles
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
python -m veritas.cli integrity                                     # check the signed chain, print head to anchor
python -m veritas.cli export --id 1 --out proof.zip                 # shareable proof bundle
python -m veritas.cli verify-bundle proof.zip                       # third-party offline check
```

### Tests

```bash
python -m pytest -q
```

## Publish to GitHub

```bash
git remote add origin https://github.com/<your-username>/veritas.git
git push -u origin main
```

Create the empty repo on github.com first (leave "Add README / .gitignore / license" unchecked). GitHub Actions then runs the
Python and contract tests automatically. Everything you register is stored in `data/`, including your signing key
(`data/signing_key.hex`); it is gitignored, so never commit or share it.

## Deploy a demo

GitHub Pages cannot run Python, so host the app on a service such as Render or Railway with this start command:

```bash
uvicorn veritas.api:app --host 0.0.0.0 --port $PORT
```

Free tiers may reset the disk, so a demo registry should be treated as temporary. Set `VERITAS_DATA_DIR` to point at a persistent volume if you need to keep records.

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

## How close to "100% verified" can it get?

Never literally 100%: no tool can prove data was *honest*. Veritas makes tampering **detectable** at four levels:

1. **Reproducibility:** `verify` recomputes code, dataset, config and report hashes from scratch.
2. **Tamper-evident registry:** every record stores the hash of the previous one (a hash chain), so editing, deleting or reordering any record is detected (`veritas integrity`, also shown in the UI).
3. **Signatures:** each record is signed with Ed25519, so a rewritten record cannot be passed off as original without the private key (`data/signing_key.hex`, never commit it).
4. **Proof bundles:** `veritas export --id 1` creates a zip (record, dataset, report) that a third party checks offline with `veritas verify-bundle proof.zip`, without access to your registry.

**Remaining gap and the fix:** whoever holds the signing key *and* the registry file could rebuild the whole chain. Close it by
publishing the chain head (`veritas integrity` prints it) somewhere you cannot edit later: a public post, a git commit,
a timestamping service, or the included smart contract. After that, any rewrite of history is provable.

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
| `GET` | `/api/integrity` | Check the signed hash chain, returns the head to publish |
| `GET` | `/api/experiments/{id}/bundle` | Download a proof bundle (.zip) |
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

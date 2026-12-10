# Veritas Guide: what it is, how the code works, how to use it

## 1. The idea in one minute

A backtest result is just a claim. Change one data row or one parameter and the numbers change, and nobody can tell which
version was the original. Veritas fixes that in three steps:

1. **Run** a backtest.
2. **Fingerprint** everything that produced the result (SHA-256 hashes).
3. **Register** the fingerprints in a signed, tamper-evident log, so anyone can later **recompute** them and prove nothing changed.

What it proves: *this exact code, on this exact data, with these exact settings, produced this exact report, and the record has not been altered since registration.*
What it does **not** prove: that the data was honest or that the strategy is any good. Hashes prove identity, not truth.

## 2. How the pieces fit

```
  CSV prices ─┐
  parameters ─┼─► quant.py (backtest) ─► report ─┐
  source code ┘                                   ├─► integrity.py (4 SHA-256 hashes)
                                                  │
                    service.py (orchestration) ◄──┘
                         │
                         ▼
   registry.py (hash chain) ◄── signing.py (Ed25519 signature)
                         │
          ┌──────────────┼───────────────┐
          ▼              ▼               ▼
       api.py (REST)   cli.py        static/ (web UI)
```

## 3. Project layout

| Path | Purpose |
|------|---------|
| `veritas/quant.py` | Loads prices, runs the backtest, computes metrics |
| `veritas/integrity.py` | SHA-256 helpers, canonical JSON, source-tree hash |
| `veritas/service.py` | Run, register, verify, export and verify proof bundles |
| `veritas/registry.py` | JSON registry with hash chain and chain checking |
| `veritas/signing.py` | Ed25519 key creation, signing and signature checks |
| `veritas/research.py` | Selection-bias study on simulated and real prices (see `docs/STUDY.md`) |
| `veritas/trials.py` | Try ledger: records every backtest and removes the luck bonus |
| `veritas/chain.py` | Writes hashes to the smart contract and checks them (web3) |
| `veritas/api.py` | FastAPI app: REST endpoints and serves the UI |
| `veritas/cli.py` | Command-line interface |
| `veritas/config.py` | Data folder location (`VERITAS_DATA_DIR`) and upload limit |
| `veritas/sample.py` | Generates synthetic prices (for testing only) |
| `veritas/static/` | The web UI: `index.html`, `style.css`, `app.js` (no build step) |
| `tests/` | pytest suite for the engine, service and API |
| `blockchain/` | Hardhat project and the `ExperimentRegistry` Solidity contract |
| `.github/workflows/ci.yml` | Runs the tests on every push |

## 4. The code, part by part

### 4.1 The backtest (`quant.py`)

**Strategy:** a moving-average crossover. Compute a *fast* and a *slow* moving average of the closing price.
When fast > slow the signal is 1 (hold the asset), otherwise 0 (hold cash).

**No look-ahead:** the signal is computed at the close of day *t* but applied to the return from *t* to *t+1*
(`signal.shift(1)`). Using today's signal on today's return would be cheating, because you cannot trade at a close you have not seen yet.

**Costs:** every position change costs `turnover × cost_bps / 10,000` of equity.

**Metrics:**

| Metric | How it is computed |
|--------|--------------------|
| Total return | final equity − 1 |
| Annualized return | final equity ^ (252 / n) − 1 |
| Volatility | standard deviation of daily returns × √252 |
| Sharpe | √252 × mean(excess return) / std(return); the risk-free rate is converted to a daily rate |
| Max drawdown | worst fall from a previous peak, measured from the starting equity of 1.0 |
| VaR 95% (1-day) | 5th percentile of daily strategy returns (historical method) |
| Buy & hold | the same asset held the whole time, for comparison |

Floats are rounded to 10 decimals so the report bytes (and therefore its hash) are the same on different machines.

`load_prices` accepts `close`, `adj close` or `price` columns (case-insensitive), sorts by date, drops duplicates, and rejects
missing, non-numeric, non-finite or non-positive prices.

### 4.2 Fingerprints (`integrity.py`, `service.py`)

| Hash | What goes in |
|------|--------------|
| `code_hash` | Every `.py` file in `veritas/` (line endings normalised so Windows and Linux agree) |
| `dataset_hash` | The exact bytes of the CSV |
| `config_hash` | Canonical JSON (sorted keys, no spaces) of the strategy parameters |
| `report_hash` | The exact bytes of the JSON report |

`create_experiment` runs the backtest, copies the dataset and report into `data/datasets/` and `data/reports/` (named by hash,
so nothing is overwritten), and registers the record.

### 4.3 The registry, chain and signatures (`registry.py`, `signing.py`)

Each record in `data/registry.json` stores:

- the four hashes, the config, the metrics and the Python/numpy/pandas versions
- `prev_hash`: the `record_hash` of the previous record (the first points to 64 zeros)
- `record_hash`: SHA-256 of the whole record, including `prev_hash`
- `signature` and `public_key`: an Ed25519 signature over `record_hash`

`check_chain()` walks the records and fails if a link is broken, contents changed, or a signature is invalid.
Writes use a lock and an atomic file replace, so the file is never half-written.

**Limit:** whoever has the private key (`data/signing_key.hex`) and the file could rebuild the whole chain. The fix is to publish the
chain head (the latest `record_hash`) somewhere you cannot edit later, such as a public post, a git commit, a timestamping service or the smart contract.

### 4.4 Verification (`service.py`)

- `verify_experiment` re-runs the stored experiment from the archived dataset (or one you supply), recomputes all four hashes, and also checks the chain.
- `export_bundle` zips `record.json`, `dataset.csv` and `report.json`. `verify_bundle` checks such a zip **without needing your registry**:
  recomputes the hashes, the record hash and the signature.

### 4.5 API and UI (`api.py`, `static/`)

FastAPI serves the UI at `/` and a REST API (interactive docs at `/docs`). The UI is plain HTML, CSS and JavaScript:
it posts the form to `/api/run` and `/api/register`, draws the equity curve as inline SVG with a hover tooltip, and lists the registry with Verify and Proof buttons.

### 4.6 The smart contract (`blockchain/`)

`ExperimentRegistry.sol` stores the four hashes as `bytes32`, the researcher's address, a timestamp and a version, and offers
`verifyHashes`. It is a separate component: the Python app does not talk to it yet.

### 4.7 Plans and anchoring (`service.py`, `chain.py`)

- `preregister` stores a record of kind `preregistration`: the config, the dataset hash and the hypothesis, signed and chained like any other record.
  `create_experiment(..., prereg_id=N)` recomputes the config and dataset hashes and raises an error if they differ from the plan.
  Verifying an experiment also checks that its plan exists, came earlier, and still matches.
- `anchor_experiment` calls `registerExperiment` on the contract and saves the transaction in `data/anchors.json` (kept outside the chain on purpose).
  `verify_experiment` then asks the contract `verifyHashes` with the freshly recomputed hashes. An attacker who rewrites the local registry and
  re-signs it still can't change what is on the chain, so the check fails.
- The anchoring test deploys the compiled contract to an in-memory chain (`tests/fixtures/ExperimentRegistry.json`), so it runs without a node.

## 5. How to use it

### Setup

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q               # includes regression and blockchain tests
```

### Web UI

```bash
uvicorn veritas.api:app --reload
```

Open <http://127.0.0.1:8000>:

1. Leave the sample data or drop your own CSV (`date`, `close`).
2. Set Fast MA, Slow MA (slow must be larger), cost in basis points and risk-free rate. Click **Run backtest**.
3. Read the metrics and chart. Click **Register fingerprints** to save them.
4. In the Registry table, click **Verify** to recompute everything, or **Proof** to download a shareable zip.
5. Copy the **chain head** and publish it somewhere public to anchor your history.

### Command line

```bash
python scripts/generate_sample_data.py
python -m veritas.cli backtest --data data/sample_prices.csv --fast 20 --slow 50
python -m veritas.cli preregister --data data/sample_prices.csv --fast 20 --slow 50 --hypothesis "trend beats cash"
python -m veritas.cli register --data data/sample_prices.csv --fast 20 --slow 50 --plan 1
python -m veritas.cli list
python -m veritas.cli verify --id 2
python -m veritas.cli anchor --id 2        # needs the env vars from the README
python -m veritas.cli integrity
python -m veritas.cli export --id 2 --out proof.zip
python -m veritas.cli verify-bundle proof.zip
```

`verify`, `integrity` and `verify-bundle` exit with code 0 on success and 1 on failure, so they work in scripts and CI.

### A good workflow

1. Decide the strategy and parameters **before** looking at results and lock them with **Lock plan first**.
2. Run and register against that plan, then anchor it on-chain or publish the chain head.
3. Later, send people the proof zip. They run `verify-bundle` and see for themselves.

## 6. Try to break it (good for demos)

The quickest way is `python scripts/tamper_demo.py`, which does all of this automatically. By hand:

1. Register an experiment, then add one row to `data/datasets/<hash>.csv` and click Verify: dataset and report checks fail.
2. Edit a number in `data/registry.json`: the UI shows "Tampering detected".
3. Edit a number **and** recompute its hash: the signature check still fails.

## 7. Changing the code

| I want to… | Edit |
|------------|------|
| Add a strategy | `quant.py` (new function), then `service.py` (config and call), then the form in `static/index.html` |
| Add a metric | `quant.py` return dict, then `metrics` list in `static/app.js` |
| Change the data folder | Set `VERITAS_DATA_DIR` |
| Use a real database | Replace `LocalRegistry` in `registry.py`, keeping the same methods |

Changing any `.py` file in `veritas/` changes `code_hash`, so older experiments will (correctly) show a code-hash mismatch.

## 8. Troubleshooting

| Problem | Cause and fix |
|---------|---------------|
| `ModuleNotFoundError` | Activate the venv and run `pip install -r requirements.txt` |
| "Need more than slow + 2 observations" | The CSV is too short for that slow window; lower it or add data |
| "CSV must contain a 'date' column and a 'close' column" | Rename your columns |
| Verify says code hash mismatch | The source changed since registration; use the same version, or re-register |
| "Archived dataset is missing" | The file in `data/datasets/` was deleted; supply the original CSV |
| Tampering detected after you edited the registry by hand | Expected; restore the original `registry.json` |
| Port already in use | `uvicorn veritas.api:app --port 8001` |

## 9. Limits and honest notes

- Educational prototype, not investment advice. The sample data is synthetic.
- One asset, one long/cash strategy.
- Anchoring is tested on an in-memory chain only. Try it on a local Hardhat node first, then a testnet.
- A plan proves what you decided before running, not that you made only one plan.
- Small floating-point differences across Python, numpy or pandas versions can change a report hash. Pin versions for strict reproducibility.
- The signing key is local. Real anti-fraud strength comes from anchoring the chain head publicly.
- The registry is a JSON file: fine for a single user, not for concurrent multi-server use.

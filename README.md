# Veritas

<img src="docs/logo.png" alt="Veritas logo" width="140">

A small tool I built to check that a trading backtest wasn't quietly changed after the fact.

### Dashboard

Capture the current dashboard after running a backtest and verifying a registered experiment. The previous screenshot has been removed because it showed outdated branding. To refresh it, follow the screenshot instructions below.

<!-- After capturing the actual website, uncomment: ![Veritas dashboard](docs/screenshot.png) -->

## Why I made this

I got interested in how easy it is to make a backtest look better than it is. Tweak a window, drop a few rows, rerun until it looks good, and nobody reading the final number can tell. I wanted to see whether a result could be locked in at the moment it was produced, so that anyone could rerun it later and check that nothing had changed.

## What it does

- takes a CSV of prices (`date`, `close`) and runs a moving-average crossover backtest (long or cash)
- reports return, volatility, Sharpe, max drawdown, 1-day VaR, and plots it against buy-and-hold
- lets you **lock a plan first** (parameters, dataset, a one-line hypothesis) before any result exists, then refuses to register a run that doesn't match it
- hashes the code, the data, the settings and the report with SHA-256
- saves those hashes in a registry where each entry is linked to the one before it and signed
- can write an experiment's hashes to the smart contract, so a rewritten local history gets caught
- can recompute everything later and tell you if anything changed
- exports a zip "proof" that someone else can check on their own machine
- includes a study on real prices of how much reporting only the best of many tries inflates a backtest
- keeps a ledger of backtests explicitly run through the ledger, so the number of tries is recorded and the luck bonus can be removed

There's a web page, a REST API and a command line.

This is a learning project. It is not investment advice, and the sample data is made up.

## Running it

Python 3.10+.

```bash
git clone https://github.com/anshumangot/veritas.git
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
python -m veritas.cli preregister --data data/sample_prices.csv --fast 20 --slow 50 --hypothesis "trend beats cash"
python -m veritas.cli register --data data/sample_prices.csv --fast 20 --slow 50 --plan 1
python -m veritas.cli verify --id 2
python -m veritas.cli integrity
python -m veritas.cli export --id 2 --out proof.zip
python -m veritas.cli verify-bundle proof.zip
```

To see every protection work, run the demo. It locks a plan, runs it, then tampers with the parameters, the data and the registry file, and shows each attempt being caught:

```bash
python scripts/tamper_demo.py
```

Your CSV needs a `date` column and a `close` column (`adj close` and `price` also work). Max 5 MB.

## How the checking works

Each experiment gets four hashes: code, dataset, config, report. Verify reruns the experiment from the saved dataset and compares all four.

On top of that, every registry entry stores the hash of the previous entry and an Ed25519 signature. Editing an entry or deleting an interior entry breaks the chain. Deleting a suffix requires comparison against an independently trusted checkpoint.

It can't be perfect. If someone has both the signing key (`data/signing_key.hex`) and the registry file, they can rebuild the
whole chain. The way around that is to post the latest chain head somewhere you can't edit later, like a public post or a git commit.
Also, matching hashes only show that nothing changed. They don't show the data was honest.

### Plans (pre-registration)

"Lock plan first" saves your parameters, your dataset hash and your hypothesis as a signed record before you run anything.
When you register the run later, it has to match that plan exactly. Change a window after seeing the result and the
registration is refused. Every plan stays in the chain, so a plan you abandoned can't be quietly deleted.

### Anchoring on a chain

This is what stops someone with the signing key from rebuilding the whole registry. An anchored experiment has its four hashes
stored in the smart contract, and Verify checks the recomputed hashes against the contract.

```bash
cd blockchain && npm install
npx hardhat node                                          # terminal 1, leave running
npx hardhat run scripts/deploy.js --network localhost     # terminal 2

export VERITAS_RPC_URL=http://127.0.0.1:8545
export VERITAS_PRIVATE_KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
python -m veritas.cli anchor --id 2
```

That private key is Hardhat's public test key, so only use it on a local node. For a real network (Sepolia) use your own key
and set `VERITAS_CONTRACT` to the deployed address. Once configured, the web page shows an Anchor button on each experiment.

More detail on the code is in [docs/GUIDE.md](docs/GUIDE.md).

## Selection-bias study (real data)

Veritas also asks why verification matters. On real prices (Brent crude and ten currencies against the US dollar, cut into 94 windows), a researcher picks the best of N moving-average rules on the first four years, and the same rule is then tested on the next two years it never saw.

| Tries | Reported Sharpe | Later Sharpe | Gap |
|---|---|---|---|
| 1 (plan fixed in advance) | 0.20 | 0.18 | 0.02 |
| 5 | 0.50 | 0.18 | 0.32 |
| 25 | 0.65 | 0.19 | 0.46 |
| 40 | 0.68 | 0.20 | 0.49 |

The strategies have an observed mean out-of-sample Sharpe of about 0.19, and reporting the best of 40 promises about 3.5 times that. In money terms, an investor putting Rs 1 crore into a best-of-25 pitch was promised about Rs 3.9 lakh a year more than was delivered. The standard textbook formula for the luck bonus predicts the size of the gap reasonably well, but it needs the number of tries, and that is what a Veritas record provides.

One result to keep in mind: in one of six settings tested, even a single plan fixed in advance overpromised. Pre-registration stops selection bias, not changes in the market.

```bash
python scripts/run_selection_study.py --real --scenario --chart study.png
python scripts/run_selection_study.py --real --register     # fingerprint it
python scripts/run_selection_study.py --verify 1            # re-run and check every hash
python scripts/run_selection_study.py --data nifty.csv reliance.csv --scenario   # your own price files
```

Your own price files (`date` and `close` columns, at least 1,500 daily rows each) can be used instead with `--data`. Full method, data checks, robustness table, dated real examples and limits are in [docs/STUDY.md](docs/STUDY.md). The price files are in `real_data/` (sources in `real_data/SOURCES.md`) so a study is tied to exact bytes.

### Try ledger

Every backtest run through the ledger is saved, winners and losers, in its own signed, hash-chained file. A report then says how many different settings were tried on a dataset and removes the textbook luck bonus for that many tries from the best Sharpe ratio.

```bash
python scripts/try_ledger.py run --data data/sample_prices.csv --fast 20 --slow 50
python scripts/try_ledger.py report --data data/sample_prices.csv
```

It only sees backtests run through it, so it makes honest disclosure checkable rather than cheating impossible.

## Advanced statistical audit

Run `python scripts/statistical_audit.py returns.csv --blocks 8` on aligned periodic strategy returns to calculate DSR and CSCV PBO. See [methodology and assumptions](docs/DIAGNOSTICS.md). This standalone audit is not part of the signed proof.

## Layout

```
veritas/     backtest, hashing, registry, signing, API, CLI, web page, study (research.py), try ledger (trials.py)
tests/       pytest tests
blockchain/  Hardhat project and the contract
scripts/     sample data, tamper demo, selection-bias study, try ledger, real-data download
real_data/   real daily prices used by the study
docs/        guide, study write-up and screenshot
```

## Trusted registry checkpoints

Run `python -m veritas.cli integrity` and retain the printed head in an independently trusted location. Later, run `python -m veritas.cli integrity --expected-head YOUR_SAVED_HEAD` to verify that exact snapshot. This detects suffix deletion or rewriting relative to the saved head. Legitimate appends also change the head; this is an exact-snapshot check, not an append-only consistency proof. A checkpoint saved alongside an editable registry is not independent.

## Release validation and AI disclosure

Windows Python 3.13 validation (user-provided terminal output): **55 passed, zero pytest warnings**, in 5.12 seconds after installing httpx2 locally. Earlier isolated validation: 53 passed, one blockchain module skipped. GitHub contract check passed; Python CI was subsequently blocked during dependency installation and needs a fresh successful run. The tamper demo, Python compilation and JavaScript syntax checks passed. Public-chain execution and browser rendering were not independently verified. See [project report](docs/Veritas_Project_Report.pdf) and [statistical diagnostics](docs/DIAGNOSTICS.md).

Claude and ChatGPT assisted development and testing. The application itself does not use an LLM or machine-learning model. The statistical methods are conventional quantitative techniques.

## Known limits

- one asset, one strategy
- floating point results can differ slightly between library versions, which changes the report hash, so pin versions if you need exact matches
- the registry is a JSON file, so it's fine for one person and not for many users at once
- anchoring has only been tested against an in-memory test chain, not Sepolia or mainnet
- the study uses one rule (moving-average crossover) on oil and currencies, and windows from different currencies are not independent, so its error bars are a bit too small
- verification shows the tries within one researcher; it does not fix picking the best of many managers
- a plan proves what you decided before running, but it can't stop you from making many plans and only showing the good one; the chain at least shows how many there were


## Hosting a demo

GitHub Pages can't run this app because it needs Python. To host a live demo, use a service that runs Python, such as Render or Railway, with this start command:

    uvicorn veritas.api:app --host 0.0.0.0 --port $PORT

The API has no production authentication; keep the demo local or behind access controls. Don't upload the `data/` folder. It holds the signing key and is listed in `.gitignore`.

## License

MIT

## Refresh the dashboard screenshot

From the repository root, start `python -m uvicorn veritas.api:app --reload`. Open http://127.0.0.1:8000, lock a plan, run a backtest, register and verify it. Capture the browser page and save it as `docs/screenshot.png`. Uncomment the image reference above. Do not use a generated mockup as execution evidence.

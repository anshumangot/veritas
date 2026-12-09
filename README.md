# Veritas

A small tool I built to check that a trading backtest wasn't quietly changed after the fact.

![screenshot](docs/screenshot.png)

## Why I made this

I got interested in how easy it is to make a backtest look better than it is I wanted to see whether a result could be locked in at the moment it was produced, so that anyone could rerun it later and check that nothing had changed.

Backtests are easy to fudge, even by accident. Tweak a window, drop a few rows, rerun until it looks good. I wanted a way to
lock a result in so anyone can rerun it later and see if it still matches.

## What it does

- takes a CSV of prices (`date`, `close`) and runs a moving-average crossover backtest (long or cash)
- reports return, volatility, Sharpe, max drawdown, 1-day VaR, and plots it against buy-and-hold
- lets you **lock a plan first** (parameters, dataset, a one-line hypothesis) before any result exists, then refuses to register a run that doesn't match it
- hashes the code, the data, the settings and the report with SHA-256
- saves those hashes in a registry where each entry is linked to the one before it and signed
- can write an experiment's hashes to the smart contract, so a rewritten local history gets caught
- can recompute everything later and tell you if anything changed
- exports a zip "proof" that someone else can check on their own machine

There's a web page, a REST API and a command line.

This is a learning project. It is not investment advice, and the sample data is made up.

## Running it

Python 3.10+.

```bash
git clone https://github.com/anshumangot/veritas.git veritas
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

On top of that, every registry entry stores the hash of the previous entry and an Ed25519 signature. If someone edits or deletes
an old entry, the chain breaks and the page says so.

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
- anchoring has only been tested against an in-memory test chain, not Sepolia or mainnet
- a plan proves what you decided before running, but it can't stop you from making many plans and only showing the good one; the chain at least shows how many there were


## Publishing to GitHub

I created an empty repository on GitHub (no README or license, since the project already has them) and pushed with:

    git remote add origin https://github.com/anshumangot/veritas.git
    git branch -M main
    git push -u origin main

The `data/` folder holds the signing key, so it is listed in `.gitignore` and never uploaded.

GitHub Pages cannot run this app because it needs Python. To host a live demo, use a service that runs Python, such as Render or Railway, with this start command:

    uvicorn veritas.api:app --host 0.0.0.0 --port $PORT

## License

MIT

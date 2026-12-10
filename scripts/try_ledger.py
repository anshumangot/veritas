"""Run backtests through the try ledger, then ask how many tries were made.

  python scripts/try_ledger.py run --data prices.csv --fast 20 --slow 50
  python scripts/try_ledger.py report --data prices.csv
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veritas.trials import disclosure, run_and_log


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one backtest and log it as a try")
    r.add_argument("--data", required=True)
    r.add_argument("--fast", type=int, required=True)
    r.add_argument("--slow", type=int, required=True)
    r.add_argument("--cost-bps", type=float, default=5.0)
    d = sub.add_parser("report", help="show how many tries were made on a dataset")
    d.add_argument("--data", required=True)
    a = p.parse_args()

    if a.cmd == "run":
        out = run_and_log(a.data, a.fast, a.slow, a.cost_bps)
        print(f"try #{out['record_id']} logged: fast {a.fast}, slow {a.slow}, Sharpe {out['report']['sharpe_ratio']:.3f}")
        return 0
    out = disclosure(a.data)
    print(f"different settings tried on this dataset: {out['tries']}")
    if out["tries"]:
        print(f"best Sharpe you could report         : {out['best_sharpe']:.3f}")
    if out["best_sharpe_after_haircut"] is not None:
        print(f"luck bonus for {out['tries']} tries (textbook)     : {out['luck_bonus']:.3f}")
        print(f"best Sharpe after removing that bonus: {out['best_sharpe_after_haircut']:.3f}")
    else:
        print("a haircut needs at least 2 tries")
    print(f"ledger chain intact: {out['chain_ok']}")
    return 0 if out["chain_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

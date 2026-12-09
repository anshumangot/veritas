import argparse
import json

from .registry import LocalRegistry
from .service import create_experiment, run_experiment, verify_experiment


def main(argv=None):
    parser = argparse.ArgumentParser(prog="veritas", description="Reproducible quant research registry")
    sub = parser.add_subparsers(dest="command", required=True)
    for command, help_ in (("backtest", "run a backtest (nothing is stored)"),
                           ("register", "run a backtest and register its fingerprints")):
        p = sub.add_parser(command, help=help_)
        p.add_argument("--data", required=True)
        p.add_argument("--fast", type=int, default=20)
        p.add_argument("--slow", type=int, default=50)
        p.add_argument("--cost-bps", type=float, default=5.0)
        p.add_argument("--risk-free", type=float, default=0.0)
    v = sub.add_parser("verify", help="recompute all hashes and compare with the registry")
    v.add_argument("--id", type=int, required=True)
    v.add_argument("--data", help="original CSV (defaults to the archived copy)")
    sub.add_parser("list", help="list registered experiments")
    args = parser.parse_args(argv)

    try:
        if args.command == "backtest":
            run = run_experiment(args.data, args.fast, args.slow, args.cost_bps, args.risk_free)
            metrics = {k: v for k, v in run["report"].items() if k != "equity_curve"}
            print(json.dumps({"metrics": metrics, "hashes": run["hashes"]}, indent=2))
        elif args.command == "register":
            record, _ = create_experiment(args.data, args.fast, args.slow, args.cost_bps, args.risk_free)
            print(json.dumps(record, indent=2))
        elif args.command == "verify":
            result = verify_experiment(args.id, args.data)
            print(json.dumps(result, indent=2))
            raise SystemExit(0 if result["verified"] else 1)
        else:
            for r in LocalRegistry().list():
                print(f"#{r['id']:<4} {r['name']:<24} {r['registered_at'][:19]}  report={r['report_hash'][:12]}")
    except KeyError:
        raise SystemExit("Experiment not found")
    except (ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"Error: {exc}")


if __name__ == "__main__":
    main()

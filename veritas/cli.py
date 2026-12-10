"""command line"""
import argparse
import json

from .registry import LocalRegistry
from .service import (anchor_experiment, create_experiment, export_bundle, preregister, run_experiment,
                      verify_bundle, verify_experiment)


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
    plan = sub.add_parser("preregister", help="lock parameters and dataset before running anything")
    plan.add_argument("--data", required=True)
    plan.add_argument("--fast", type=int, default=20)
    plan.add_argument("--slow", type=int, default=50)
    plan.add_argument("--cost-bps", type=float, default=5.0)
    plan.add_argument("--risk-free", type=float, default=0.0)
    plan.add_argument("--hypothesis", default="")
    sub.choices["register"].add_argument("--plan", type=int, help="id of a pre-registered plan to run against")
    anc = sub.add_parser("anchor", help="write an experiment's hashes to the smart contract")
    anc.add_argument("--id", type=int, required=True)
    v = sub.add_parser("verify", help="recompute all hashes and compare with the registry")
    v.add_argument("--id", type=int, required=True)
    v.add_argument("--data", help="original CSV (defaults to the archived copy)")
    sub.add_parser("list", help="list registered experiments")
    integrity = sub.add_parser("integrity", help="check the signed hash chain and print the head to publish/anchor")
    integrity.add_argument("--expected-head", help="independently trusted current registry head")
    e = sub.add_parser("export", help="write a proof bundle (.zip) for third-party verification")
    e.add_argument("--id", type=int, required=True)
    e.add_argument("--out", default=None)
    b = sub.add_parser("verify-bundle", help="verify a proof bundle offline")
    b.add_argument("bundle")
    args = parser.parse_args(argv)

    try:
        if args.command == "backtest":
            run = run_experiment(args.data, args.fast, args.slow, args.cost_bps, args.risk_free)
            metrics = {k: v for k, v in run["report"].items() if k != "equity_curve"}
            print(json.dumps({"metrics": metrics, "hashes": run["hashes"]}, indent=2))
        elif args.command == "register":
            record, _ = create_experiment(args.data, args.fast, args.slow, args.cost_bps, args.risk_free,
                                          prereg_id=args.plan)
            print(json.dumps(record, indent=2))
        elif args.command == "preregister":
            print(json.dumps(preregister(args.data, args.fast, args.slow, args.cost_bps, args.risk_free,
                                         args.hypothesis), indent=2))
        elif args.command == "anchor":
            print(json.dumps(anchor_experiment(args.id), indent=2))
        elif args.command == "verify":
            result = verify_experiment(args.id, args.data)
            print(json.dumps(result, indent=2))
            raise SystemExit(0 if result["verified"] else 1)
        elif args.command == "integrity":
            res = LocalRegistry().check_chain(args.expected_head)
            print(json.dumps(res, indent=2))
            raise SystemExit(0 if res["ok"] else 1)
        elif args.command == "export":
            print("Wrote", export_bundle(args.id, args.out or f"veritas_proof_{args.id}.zip"))
        elif args.command == "verify-bundle":
            result = verify_bundle(args.bundle)
            print(json.dumps(result, indent=2))
            raise SystemExit(0 if result["verified"] else 1)
        else:
            for r in LocalRegistry().list():
                print(f"#{r['id']:<4} {r['name']:<24} {r['registered_at'][:19]}  {r.get('kind', 'experiment')}")
    except KeyError:
        raise SystemExit("Experiment not found")
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        raise SystemExit(f"Error: {exc}")


if __name__ == "__main__":
    main()

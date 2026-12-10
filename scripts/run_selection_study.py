"""Run the selection-bias study from the command line.

  python scripts/run_selection_study.py                    # simulated zero-edge data
  python scripts/run_selection_study.py --real             # real prices in real_data/ (Brent + 10 currencies)
  python scripts/run_selection_study.py --data a.csv b.csv # your own price files (date, close), e.g. Nifty 50 and stocks
  python scripts/run_selection_study.py --register         # also store it in the Veritas registry
  python scripts/run_selection_study.py --verify 3         # re-run registered study #3 and check it
  python scripts/run_selection_study.py --lemons           # the market-for-lemons toy model
"""
import argparse
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from veritas.research import (default_config, lemons_market, pitch_scenario, register_study, run_study,
                              verify_study, windows_source)


def print_table(report: dict) -> None:
    print(f"\n{report['paths']} path(s), {report['days_per_path']} days each "
          f"({report['train_days']} to choose a strategy, {report['test_days']} to test it), "
          f"{report['combinations_available']} strategies on the menu\n")
    head = (f"{'tries':>6} {'reported':>10} {'out-of-sample':>14} {'inflation':>10} {'+/- s.e.':>9} "
            f"{'textbook':>9} {'Sharpe>=1 (reported)':>21}")
    print(head)
    print("-" * len(head))
    for r in report["rows"]:
        se = "n/a" if r["inflation_std_error"] is None else f"{r['inflation_std_error']:.3f}"
        print(f"{r['tries']:>6} {r['reported_sharpe']:>10.3f} {r['out_of_sample_sharpe']:>14.3f} "
              f"{r['inflation']:>10.3f} {se:>9} {r['textbook_inflation']:>9.3f} {r['share_reported_sharpe_ge_1']:>20.0%}")
    print("\nSharpe ratio = return per unit of risk (higher looks better). 'tries' = how many strategies the "
          "researcher tested before reporting the best. 1 try = a plan fixed in advance.\n"
          "'textbook' = the luck bonus predicted by the standard formula (assumes independent tries).")


def print_cases(report: dict) -> None:
    if not report.get("cases"):
        return
    print("\nREAL CASES (each: a strategy picked as the best of "
          f"{report['cases'][0]['tries']} on the first period, then tested on the next):")
    for c in report["cases"]:
        print(f"  {c['label']:>13}: {c['series']:<8} chose on {c['start']} to {c['train_end']}  "
              f"promised Sharpe {c['promised_sharpe']:+.2f}  ->  later ({c['train_end']} to {c['end']}) delivered {c['delivered_sharpe']:+.2f}")
    print("  (the three are the largest, the median and the smallest gap among all windows, not hand-picked)")


def print_lemons(a) -> None:
    m = lemons_market(a.honest_sharpe, a.cost, a.selector_share)
    print("\nMARKET FOR LEMONS (toy model; the inputs below are assumptions, not findings)")
    print(f"  honest researchers' true Sharpe {a.honest_sharpe}, cost of running {a.cost}, "
          f"share of pitches that are best-of-many {a.selector_share:.0%}")
    print(f"  without verification: investors can only value the average pitch = {m['pooled_value_without_verification']:.3f} "
          f"-> honest researchers {'stay' if m['honest_stays_without_verification'] else 'LEAVE the market'}")
    print(f"  with verification (tries visible): honest pitches are valued at {m['honest_value_with_verification']} "
          f"-> honest researchers {'stay' if m['honest_stays_with_verification'] else 'leave'}")
    print(f"  honest researchers start leaving once best-of-many pitches exceed {m['selector_share_where_honest_leave']:.0%} of the market")


def rupees(x: float) -> str:
    """Format money the Indian way, e.g. 5,47,937."""
    sign, s = ("-" if x < 0 else ""), str(int(round(abs(x))))
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return f"{sign}Rs {','.join(parts + [tail])}" if parts else f"{sign}Rs {tail}"


def print_scenario(report: dict, tries: int, capital: float, real: bool = False) -> None:
    sc = pitch_scenario(report, tries, capital)
    a, b = sc["plan_fixed_in_advance"], sc["best_of_many_tries"]
    print(f"\nHYPOTHETICAL SITUATION: an investor puts {rupees(capital)} into a manager's strategy.")
    if real:
        print("The prices are real, so part of a promise may be a genuine edge and part luck. The shortfall below is\n"
              "the part of the promise that did not carry over to later data.\n")
    else:
        print("In this simulated world no strategy has a real edge, so any promised profit is luck.\n")
    for label, c in (("A. Manager fixed ONE plan in advance (verified)", a),
                     (f"B. Manager secretly tried {tries} ideas, showed the best", b)):
        se = "" if c["shortfall_std_error"] is None else f" (+/- {c['shortfall_std_error']:.2f})"
        print(label)
        print(f"   promised  : {c['promised_yearly_return_pct']:+.2f}% a year")
        print(f"   delivered : {c['delivered_yearly_return_pct']:+.2f}% a year")
        print(f"   shortfall : {c['shortfall_pct_points']:+.2f} points{se}  = {rupees(c['shortfall_per_year_money'])} a year\n")
    print("A small shortfall in case A means the promise matched reality. A large one in case B is the cost of "
          "hidden tries. A Veritas record makes the number of tries visible, so an investor can tell A from B.")


def save_chart(report: dict, path: str) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed, so no chart was drawn (pip install matplotlib)")
        return
    rows = report["rows"]
    n = [r["tries"] for r in rows]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(n, [r["reported_sharpe"] for r in rows], marker="o", color="#c0392b", label="Reported (best of N, first period)")
    ax.plot(n, [r["out_of_sample_sharpe"] for r in rows], marker="o", color="#1f4e79", label="Same strategy on later, unseen data")
    ax.plot(n, [r["out_of_sample_sharpe"] + r["textbook_inflation"] for r in rows], ls="--", color="#7f7f7f",
            label="Textbook prediction (later Sharpe + luck bonus)")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xlabel("Strategies tried before reporting the best")
    ax.set_ylabel("Sharpe ratio")
    ax.set_title("Reporting the best of many tries inflates results")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    print(f"chart saved to {path}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", nargs="+", metavar="CSV", help="your own price files with date and close columns; each needs at least train-days + test-days rows")
    p.add_argument("--real", action="store_true", help="use the real price files in real_data/")
    p.add_argument("--train-days", type=int, default=1000, help="days used to choose a strategy (--real)")
    p.add_argument("--test-days", type=int, default=500, help="days used to test it afterwards (--real)")
    p.add_argument("--lemons", action="store_true", help="print the market-for-lemons toy model and stop")
    p.add_argument("--honest-sharpe", type=float, default=0.5, help="lemons model: honest researchers' true Sharpe")
    p.add_argument("--cost", type=float, default=0.3, help="lemons model: cost of running, in Sharpe units")
    p.add_argument("--selector-share", type=float, default=0.5, help="lemons model: share of best-of-many pitches")
    p.add_argument("--paths", type=int, default=200, help="simulated price paths")
    p.add_argument("--days", type=int, default=1250, help="days per simulated path")
    p.add_argument("--drift", type=float, default=0.0, help="daily drift of simulated prices (0 = no edge)")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--register", action="store_true", help="fingerprint and register the study")
    p.add_argument("--verify", type=int, metavar="ID", help="re-run a registered study and check its hashes")
    p.add_argument("--chart", metavar="PNG", help="save a chart to this file")
    p.add_argument("--scenario", action="store_true", help="print the investor hypothetical situation")
    p.add_argument("--tries", type=int, default=25, help="hidden tries in the scenario (must be in the table)")
    p.add_argument("--capital", type=float, default=10_000_000, help="money the investor commits (default Rs 1 crore)")
    a = p.parse_args()

    if a.lemons:
        print_lemons(a)
        return 0

    real_files = sorted(glob.glob(str(Path(__file__).resolve().parents[1] / "real_data" / "*.csv")))
    if a.verify is not None:
        out = verify_study(a.verify, data_path=a.data or None)
        print(out)
        return 0 if out["verified"] else 1

    if a.real and a.data:
        sys.exit("Use either --real or --data, not both")
    if a.real:
        if not real_files:
            sys.exit("No files in real_data/. Run scripts/prepare_real_data.py first.")
        a.data = real_files
    if a.data:
        missing = [f for f in a.data if not Path(f).is_file()]
        if missing:
            sys.exit(f"File not found: {missing[0]}")
        # each file is cut into train/test windows
        config = default_config(source=windows_source(a.data, a.train_days, a.test_days), perms_per_path=20)
    else:
        config = default_config(source={"type": "simulated", "paths": a.paths, "days": a.days,
                                        "seed": a.seed, "daily_vol": 0.01, "daily_drift": a.drift})
    try:
        report = run_study(config, a.data)
    except ValueError as exc:
        sys.exit(f"Error: {exc}")
    print_table(report)
    print_cases(report)
    if a.scenario:
        print_scenario(report, a.tries, a.capital, real=bool(a.real or a.data))
    if a.chart:
        save_chart(report, a.chart)
    if a.register:
        rec = register_study(config, report, a.data)
        print(f"\nregistered as record #{rec['id']}  report_hash {rec['report_hash'][:16]}...")
        print(f"verify it any time with: python scripts/run_selection_study.py --verify {rec['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

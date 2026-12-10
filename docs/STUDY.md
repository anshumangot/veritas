# The selection-bias study

The rest of Veritas proves a result was not changed. This part asks why that matters, using real prices.

## The question

When a researcher tries many strategies and reports only the best, how much does that inflate the result, how much is that worth to an investor, and does the standard textbook correction predict it?

## Why it is an economics problem

This is a hidden-action problem with information asymmetry. The researcher knows how many ideas were tried and the investor does not, so an inflated pitch looks like an honest one. Money then flows toward strategies chosen by luck. A Veritas record makes the number of tries checkable, which narrows the information gap.

## The method

- **Data:** real daily prices, Brent crude oil and ten currencies against the US dollar, from decades of history (see `real_data/SOURCES.md`). Each history is cut into non-overlapping windows. In each window the researcher chooses a strategy on the first 1,000 trading days (about 4 years) and it is then tested on the next 500 days it never saw. This gives 94 real windows.
- **Strategy menu:** 47 moving-average crossover rules (long or cash, costs included, no look-ahead).
- **The researcher:** tries N rules from the menu in random order and reports the best on the first period. N = 1 is a plan fixed in advance (a Veritas pre-registered plan). The study repeats the random order 20 times per window.
- **Measure:** the gap between the reported Sharpe ratio and the Sharpe ratio on the later unseen period.
- **Benchmark:** the textbook luck bonus for keeping the best of N tries (the expected maximum of N independent draws, Bailey and Lopez de Prado), scaled by how much Sharpe varies across the menu.

### Data checks

The price files come from public mirrors of official series, and They were not compared with the original sources, so spot-check a few values before relying on them. What was checked: there are no duplicate dates, no unreadable values, and the largest one-day moves match known events (the 1976 Australian and 1984 New Zealand devaluations, India's rupee devaluation in July 1991, the Gulf War oil drop in January 1991, the Swiss franc shock in January 2015, Brexit in June 2016, and Brent's fall to $9.12 on 21 April 2020).

Your own price files (for example the Nifty 50 or large Indian stocks) need `date` and `close` columns and at least 1,500 daily rows each, so that one window of 1,000 days to choose a strategy and 500 to test it fits.

## Results (94 real windows)

| Tries | Reported Sharpe | Later Sharpe | Gap | Standard error | Textbook luck bonus |
|---|---|---|---|---|---|
| 1 | 0.20 | 0.18 | 0.02 | 0.10 | 0.00 |
| 5 | 0.50 | 0.18 | 0.32 | 0.10 | 0.31 |
| 10 | 0.58 | 0.19 | 0.38 | 0.10 | 0.41 |
| 25 | 0.65 | 0.19 | 0.46 | 0.10 | 0.52 |
| 40 | 0.68 | 0.20 | 0.49 | 0.10 | 0.57 |

What this says:

1. **The strategies have a small real edge**, about 0.19 Sharpe on later data, the same whatever N is.
2. **Hidden tries add a large promise that is not real.** Reporting the best of 40 promises 0.68, about 3.5 times what is delivered.
3. **The textbook formula is close but overstates slightly** (0.57 predicted, 0.49 measured). That is expected, because similar rules are correlated, so 40 tries are worth fewer than 40 independent draws.
4. **Verification is what makes a correction possible.** The formula needs the number of tries. Only a record of the tries, which is what a Veritas registration provides, lets an investor apply it.

### Robustness

| Setting | Windows | Gap, 1 try | Gap, 40 tries | Extra from tries | Textbook |
|---|---|---|---|---|---|
| All series, 1000 train / 500 test (main) | 94 | +0.02 | +0.49 | +0.47 | 0.57 |
| All series, 750 / 500 | 114 | +0.11 | +0.71 | +0.61 | 0.67 |
| All series, 1500 / 500 | 71 | +0.53 | +0.89 | +0.36 | 0.43 |
| All series, 1000 / 250 | 114 | +0.05 | +0.51 | +0.46 | 0.55 |
| Currencies only, 1000 / 500 | 88 | +0.03 | +0.45 | +0.42 | 0.57 |
| Brent only, 1000 / 500 | 6 | +0.39 | +0.96 | +0.57 | 0.51 |

Hidden tries add between 0.36 and 0.61 of extra inflation in every setting. One result is a warning, not a footnote: in the 1500 / 500 setting even a single fixed plan overpromised by 0.53. A plan fixed in advance stops selection bias, but it cannot stop markets from changing. Pre-registration fixes one problem, not all of them.

## The hypothetical situation, built on the real numbers

**An investor puts Rs 1 crore into a manager's strategy because of a backtest.**

- **Case A, one plan fixed in advance:** promised +2.30% a year, delivered +2.29%. The shortfall is +0.02 points (plus or minus 0.83), which is nothing.
- **Case B, the manager secretly tried 25 ideas and showed the best:** promised +6.02% a year, delivered +2.17%. The shortfall is +3.85 points (plus or minus 0.99), about **Rs 3.9 lakh a year**.

Dated real examples from the same study, each a strategy picked as the best of 40 and then tested on the next period (these are the largest, median and smallest gap among all windows, not hand-picked):

- **Largest gap, Brent crude:** chosen on July 2014 to June 2018 data with a promised Sharpe of +0.78. Over the next two years (to June 2020, including the 2020 oil crash) it delivered -1.48.
- **Typical gap, USD/SEK:** chosen on 1983 to 1986 data with a promised Sharpe of +0.68, and it delivered +0.07 afterwards.
- **Smallest gap, USD/INR:** chosen on 1979 to 1982 data with a promised +0.92, and it delivered +3.14. India's rupee was a managed rate in those years, so treat this one with care.

## Market for lemons (a toy model, with assumptions)

Run `python scripts/run_selection_study.py --lemons`.

Two kinds of pitches look identical to an investor who cannot see the tries: honest ones (one plan, true Sharpe 0.5) and best-of-many ones (true Sharpe 0). If investors can only value the average pitch and half the pitches are best-of-many, the average is worth 0.25. If running a strategy costs 0.3, honest researchers lose money and leave, which makes the average worse still (Akerlof, 1970). With verification the tries are visible, so honest pitches are valued at 0.5 and stay. The numbers here are assumptions to explore, not findings from the data.

## How to run it

```bash
python scripts/run_selection_study.py --real --scenario --chart study.png     # the real-data study
python scripts/run_selection_study.py --real --register                       # fingerprint and register it
python scripts/run_selection_study.py --verify 1                              # re-run and check all hashes
python scripts/run_selection_study.py --data nifty.csv reliance.csv --scenario   # your own price files
python scripts/run_selection_study.py                                         # simulated zero-edge version
python scripts/run_selection_study.py --lemons                                # the lemons toy model
```

## Making the tries visible: the try ledger

The study shows that the hidden number of tries is what inflates a result, so Veritas now records it. Every backtest run through `scripts/try_ledger.py` is written to its own signed, hash-chained file (`data/trials.json`), winners and losers alike. A later report states how many different settings were tried on a dataset and removes the textbook luck bonus for that many tries from the best Sharpe ratio.

```bash
python scripts/try_ledger.py run --data prices.csv --fast 20 --slow 50
python scripts/try_ledger.py report --data prices.csv
```

On the sample data, 7 tries produced a best Sharpe of -0.03, and removing the luck bonus for 7 tries (0.70) gives -0.73. Re-running the same settings does not count as a new try, and editing an old entry breaks the chain.

Limit: the ledger only sees backtests run through it. Someone who runs the engine somewhere else can still hide tries. It makes honest disclosure easy and checkable. It does not make cheating impossible.

## Limits (read these before you present)

- **Windows from different currencies are not independent** because all of them move against the US dollar. The standard errors above are therefore a bit too small.
- **One rule and a small menu:** moving-average crossover, long or cash, 47 parameter pairs. Real researchers try many more kinds of ideas.
- **Currencies and oil, not stocks.** These are the long daily histories available openly. The study is not about any particular stock market.
- **The results are not a forecast.** The money figures illustrate the size of the effect.
- **Verification does not fix selection across managers:** picking the best of 100 one-idea managers still carries luck. Veritas shows the tries within one researcher only.
- **The lemons model uses assumed numbers.**

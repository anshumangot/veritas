# Statistical audit

`python scripts/statistical_audit.py returns.csv --blocks 8`

Input: chronological, aligned periodic net returns, one numeric column per candidate strategy; optional `date` column. Include all disclosed candidates, not just winners. Row count must be divisible by the even block count (4–12). Constant returns in a split are rejected rather than assigned a misleading Sharpe.

PSR uses the normal CDF of `(SR - benchmark) * sqrt(T-1) / sqrt(1 - skew*SR + (kurtosis-1)*SR^2/4)`, with ordinary (not excess) kurtosis. All Sharpe inputs are per-period, not annualized. DSR uses the observed sample standard deviation of candidate Sharpes and the Euler-gamma approximation to the expected maximum of independent zero-mean normal draws. This is an approximation, not a correction for serial dependence or correlated trials. PSR and DSR are not posterior probabilities of profitability.

PBO partitions aligned returns into equal contiguous blocks and evaluates all combinations of half the blocks for selection, using the complement for evaluation. It reports the fraction of splits where the selected strategy ranks at or below the median out of sample; tied winners are averaged. CSCV is not a chronological walk-forward test. This audit is separate from the signed registry and existing study; it does not establish completeness of disclosure.

References: Bailey and López de Prado (2014), *The Deflated Sharpe Ratio*, Journal of Portfolio Management; Bailey et al. (2017), *The Probability of Backtest Overfitting*, Journal of Computational Finance.

## Local validation of this upgrade

Python 3.13: 53 passed, one blockchain test module skipped (Web3 unavailable). Tamper demo passed. JavaScript syntax and Python compilation passed. Synthetic audit (800 rows, five candidates, NumPy seed 42): DSR 0.5133077331, PBO 0.5857142857 across 70 splits. These are smoke-test values, not empirical market findings. Browser rendering, public-chain deployment and original upstream data provenance were not verified. Registry suffix truncation can now be detected using the CLI exact-snapshot check against an externally trusted checkpoint. Existing proof bundles may require the original source version because the source-tree fingerprint changes with this upgrade. The revised project report includes a release addendum distinguishing historical research from current validation.

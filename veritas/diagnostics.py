"""Standalone statistical diagnostics; inputs are periodic net returns."""
from itertools import combinations
from math import sqrt, isfinite
from statistics import NormalDist
import numpy as np


def probabilistic_sharpe(returns, benchmark=0.0):
    """PSR against a per-period Sharpe benchmark; IID approximation."""
    x = np.asarray(returns, dtype=float)
    if x.ndim != 1 or len(x) < 4 or not np.isfinite(x).all() or not isfinite(benchmark):
        raise ValueError('Need at least four finite periodic returns and a finite benchmark')
    sd = x.std(ddof=1)
    if sd == 0:
        raise ValueError('Sharpe undefined for constant returns')
    sr = x.mean() / sd
    z = (x-x.mean()) / x.std()
    skew, kurt = np.mean(z**3), np.mean(z**4)
    variance = 1-skew*sr+(kurt-1)*sr**2/4
    if variance <= 0:
        raise ValueError('Invalid Sharpe variance estimate')
    return float(NormalDist().cdf((sr-benchmark)*sqrt(len(x)-1)/sqrt(variance)))


def deflated_sharpe(returns, trial_sharpes):
    """DSR using observed per-period trial Sharpe dispersion; independent-trial approximation."""
    s = np.asarray(trial_sharpes, dtype=float)
    if s.ndim != 1 or len(s)<2 or not np.isfinite(s).all():
        raise ValueError('Need at least two finite trial Sharpes')
    n = len(s); normal = NormalDist(); gamma = 0.5772156649015329
    threshold = s.std(ddof=1)*((1-gamma)*normal.inv_cdf(1-1/n)+gamma*normal.inv_cdf(1-1/(n*np.e)))
    return {'benchmark_periodic_sharpe': float(threshold), 'dsr': probabilistic_sharpe(returns, threshold), 'trials': n}


def probability_of_overfitting(returns, blocks=8):
    """CSCV PBO using mean return / sample volatility, average ranks for ties."""
    x = np.asarray(returns, dtype=float)
    if x.ndim != 2 or x.shape[1]<2 or not np.isfinite(x).all() or not isinstance(blocks,int) or blocks<4 or blocks>12 or blocks%2 or len(x)%blocks or len(x)<2*blocks:
        raise ValueError('Need finite aligned strategy returns, 4–12 even blocks, equal blocks of at least two rows')
    parts = np.split(x, blocks); losses=[]
    def score(a):
        sd=a.std(axis=0,ddof=1)
        if np.any(sd==0):
            raise ValueError('Constant strategy returns in a split')
        return a.mean(axis=0)/sd
    for ids in combinations(range(blocks), blocks//2):
        train=score(np.concatenate([parts[i] for i in ids])); test=score(np.concatenate([parts[i] for i in range(blocks) if i not in ids]))
        winners=np.flatnonzero(train==train.max())
        ranks=[(np.sum(test<test[w])+(np.sum(test==test[w])+1)/2)/(len(test)+1) for w in winners]
        losses.append(np.mean(np.asarray(ranks)<=0.5))
    return {'pbo':float(np.mean(losses)), 'splits':len(losses), 'blocks':blocks}

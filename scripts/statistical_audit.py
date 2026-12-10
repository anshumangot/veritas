"""Audit aligned periodic strategy returns from a CSV (one column per strategy)."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from veritas.diagnostics import deflated_sharpe, probability_of_overfitting

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv'); p.add_argument('--blocks',type=int,default=8)
    a=p.parse_args()
    frame=pd.read_csv(a.csv).drop(columns=['date'],errors='ignore')
    x=frame.to_numpy(dtype=float)
    pbo=probability_of_overfitting(x,a.blocks)
    sharpes=x.mean(axis=0)/x.std(axis=0,ddof=1)
    best=int(np.argmax(sharpes))
    print(json.dumps({'selected_strategy':str(frame.columns[best]), **deflated_sharpe(x[:,best],sharpes), **pbo},indent=2))
if __name__=='__main__': main()

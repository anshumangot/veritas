import numpy as np
import pytest
from veritas.diagnostics import probabilistic_sharpe, deflated_sharpe, probability_of_overfitting
from veritas.registry import LocalRegistry
from veritas.quant import backtest_ma, load_prices

def test_psr_direction():
    x=np.tile([-.01,.02,.03,-.005],100)
    assert probabilistic_sharpe(x)>0.99
    assert probabilistic_sharpe(-x)<0.01

def test_dsr_penalty():
    x=np.tile([-.01,.02,.03,-.005],20)
    assert deflated_sharpe(x,[0,.2,.4])['dsr'] < probabilistic_sharpe(x)

def test_pbo():
    x=np.tile([[.01,-.01],[.02,-.02]],(8,1))
    assert probability_of_overfitting(x,4)=={'pbo':0.,'splits':6,'blocks':4}

def test_constant_rejected():
    with pytest.raises(ValueError): probabilistic_sharpe([1]*8)

def test_reordered_registry(tmp_path):
    r=LocalRegistry(tmp_path/'r.json'); r.register({'name':'a'}); r.register({'name':'b'}); r._write(r._read()[::-1]); assert not r.check_chain()['ok']

def test_missing_signature(tmp_path):
    r=LocalRegistry(tmp_path/'r.json'); r.register({'name':'a'}); records=r._read(); del records[0]['signature']; r._write(records); assert not r.check_chain()['ok']

@pytest.mark.parametrize('cost',[float('nan'),float('inf'),10000])
def test_invalid_cost(sample_csv,cost):
    with pytest.raises(ValueError): backtest_ma(load_prices(sample_csv),10,30,cost)

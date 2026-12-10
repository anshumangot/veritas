import zipfile
import pytest
from fastapi.testclient import TestClient
from veritas.api import app
from veritas.config import data_dir
from veritas.service import create_experiment, export_bundle, verify_bundle, preregister

@pytest.mark.parametrize('cost,rate', [(10000,0),(float('nan'),0),(5,-1),(5,float('inf'))])
def test_plan_rejects_invalid_parameters(sample_csv,cost,rate):
    with pytest.raises(ValueError):
        preregister(sample_csv,10,30,cost,rate)

def test_report_bytes_tampering(sample_csv,tmp_path):
    create_experiment(sample_csv,10,30)
    src=export_bundle(1,tmp_path/'original.zip')
    dst=tmp_path/'changed.zip'
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst,'w') as b:
        for name in a.namelist():
            b.writestr(name,b'{}' if name=='report.json' else a.read(name))
    result=verify_bundle(dst)
    assert not result['verified'] and not result['checks']['bundled_report_hash']

def test_corrupt_registry_api():
    (data_dir()/'registry.json').write_text('{broken')
    assert TestClient(app).get('/api/integrity').status_code==503

def test_hash_only_cannot_export():
    c=TestClient(app)
    h='a'*64
    r=c.post('/experiments',json=dict(name='x',code_hash=h,dataset_hash=h,config_hash=h,report_hash=h)).json()
    assert c.get(f"/api/experiments/{r['id']}/bundle").status_code==400

def test_dashboard_logs_trials():
    from veritas.registry import LocalRegistry
    c=TestClient(app)
    assert c.post('/api/run',data={'fast':10,'slow':30}).status_code==200
    assert c.post('/api/register',data={'fast':12,'slow':30}).status_code==200
    assert len(LocalRegistry(data_dir()/'trials.json').list())==2

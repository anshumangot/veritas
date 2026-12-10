import json
from veritas.registry import LocalRegistry

def test_checkpoint_detects_suffix_removal(tmp_path):
    r=LocalRegistry(tmp_path/'registry.json')
    r.register({'name':'first'})
    r.register({'name':'second'})
    head=r.head()
    assert r.check_chain(head)['ok']
    r._write(r._read()[:-1])
    assert r.check_chain()['ok']
    assert not r.check_chain(head)['ok']

def test_missing_id_is_reported(tmp_path):
    r=LocalRegistry(tmp_path/'registry.json')
    r.register({'name':'first'})
    records=r._read(); del records[0]['id']; r._write(records)
    assert not r.check_chain()['ok']

def test_null_signature_is_reported(tmp_path):
    r=LocalRegistry(tmp_path/'registry.json')
    r.register({'name':'first'})
    records=r._read(); records[0]['signature']=None; r._write(records)
    assert not r.check_chain()['ok']

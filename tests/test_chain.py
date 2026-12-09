import json
from pathlib import Path

import pytest

pytest.importorskip("web3")
pytest.importorskip("eth_tester")
from web3 import EthereumTesterProvider, Web3

from veritas.chain import ChainAnchor
from veritas.service import anchor_experiment, create_experiment, verify_experiment

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "ExperimentRegistry.json").read_text())


@pytest.fixture
def anchor():
    w3 = Web3(EthereumTesterProvider())
    deployer = w3.eth.accounts[0]
    contract = w3.eth.contract(abi=FIXTURE["abi"], bytecode=FIXTURE["bytecode"])
    receipt = w3.eth.wait_for_transaction_receipt(contract.constructor().transact({"from": deployer}))
    return ChainAnchor(w3, receipt["contractAddress"], account=deployer)


def test_anchor_and_verify_onchain(sample_csv, anchor):
    record, _ = create_experiment(sample_csv, 10, 30)
    info = anchor_experiment(record["id"], anchor=anchor)
    assert info["onchain_id"] == 1
    res = verify_experiment(record["id"], anchor=anchor)
    assert res["onchain"] == {"anchored": True, "checked": True, "match": True, "tx_hash": info["tx_hash"]}
    assert res["verified"]
    with pytest.raises(ValueError):
        anchor_experiment(record["id"], anchor=anchor)


def test_onchain_catches_a_fully_rewritten_history(sample_csv, anchor):
    from veritas.config import data_dir
    from veritas.registry import LocalRegistry, compute_record_hash
    from veritas.service import run_experiment
    from veritas.signing import sign
    record, _ = create_experiment(sample_csv, 10, 30)
    anchor_experiment(record["id"], anchor=anchor)

    data_file = Path(record["dataset_file"])
    data_file.write_text(data_file.read_text() + "2030-01-01,150\n")
    forged = run_experiment(data_file, 10, 30)["hashes"]
    path = data_dir() / "registry.json"
    records = json.loads(path.read_text())
    records[0].update(forged)
    records[0]["record_hash"] = compute_record_hash(records[0])
    records[0]["signature"], records[0]["public_key"] = sign(records[0]["record_hash"])
    path.write_text(json.dumps(records))

    assert LocalRegistry().check_chain()["ok"]
    res = verify_experiment(record["id"], anchor=anchor)
    assert all(res["checks"].values()) and res["chain_ok"]
    assert res["onchain"]["match"] is False
    assert not res["verified"]

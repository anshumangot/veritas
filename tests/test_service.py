import pytest

from veritas.registry import LocalRegistry
from veritas.service import create_experiment, run_experiment, verify_experiment


def test_register_then_verify_roundtrip(sample_csv):
    record, _ = create_experiment(sample_csv, 10, 30)
    assert record["id"] == 1
    result = verify_experiment(1)
    assert result["verified"] and all(result["checks"].values())


def test_run_is_deterministic(sample_csv):
    assert run_experiment(sample_csv, 10, 30)["hashes"] == run_experiment(sample_csv, 10, 30)["hashes"]


def test_tampered_dataset_fails_verification(sample_csv, tmp_path):
    create_experiment(sample_csv, 10, 30)
    tampered = tmp_path / "tampered.csv"
    tampered.write_text(sample_csv.read_text() + "2030-01-01,999\n")
    result = verify_experiment(1, tampered)
    assert not result["verified"]
    assert result["checks"]["dataset_hash"] is False


def test_same_config_different_data_keep_distinct_reports(sample_csv, tmp_path):
    from veritas.sample import write_sample_prices
    other = write_sample_prices(tmp_path / "other.csv", seed=99)
    create_experiment(sample_csv, 10, 30)
    create_experiment(other, 10, 30)
    assert verify_experiment(1)["verified"] and verify_experiment(2)["verified"]


def test_unknown_experiment():
    with pytest.raises(KeyError):
        verify_experiment(42)


def test_registry_ids_increment():
    reg = LocalRegistry()
    assert reg.register({"x": 1})["id"] == 1
    assert reg.register({"x": 2})["id"] == 2


def test_chain_detects_tampering(sample_csv):
    import json
    from veritas.config import data_dir
    create_experiment(sample_csv, 10, 30)
    create_experiment(sample_csv, 12, 30)
    reg = LocalRegistry()
    assert reg.check_chain()["ok"]
    path = data_dir() / "registry.json"
    records = json.loads(path.read_text())
    records[0]["metrics"]["sharpe_ratio"] = 9.99          # edit a number after the fact
    path.write_text(json.dumps(records))
    res = reg.check_chain()
    assert not res["ok"] and res["broken_at"] == 1
    path.write_text(json.dumps(records[1:]))               # delete the first record
    assert not reg.check_chain()["ok"]


def test_signature_forgery_rejected(sample_csv):
    import json
    from veritas.config import data_dir
    from veritas.registry import compute_record_hash
    create_experiment(sample_csv, 10, 30)
    path = data_dir() / "registry.json"
    records = json.loads(path.read_text())
    records[0]["metrics"]["sharpe_ratio"] = 9.99
    records[0]["record_hash"] = compute_record_hash(records[0])   # re-hash but cannot re-sign
    path.write_text(json.dumps(records))
    assert LocalRegistry().check_chain()["reason"] == "signature is invalid"


def test_bundle_roundtrip_and_tamper(sample_csv, tmp_path):
    import zipfile
    from veritas.service import export_bundle, verify_bundle
    create_experiment(sample_csv, 10, 30)
    bundle = export_bundle(1, tmp_path / "proof.zip")
    assert verify_bundle(bundle)["verified"]
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(bad, "w") as dst:
        for n in src.namelist():
            data = src.read(n)
            dst.writestr(n, data + b"2030-01-01,999\n" if n == "dataset.csv" else data)
    res = verify_bundle(bad)
    assert not res["verified"] and res["checks"]["dataset_hash"] is False

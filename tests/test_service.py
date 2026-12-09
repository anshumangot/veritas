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

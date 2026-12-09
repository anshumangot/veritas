import pytest

from veritas.sample import write_sample_prices
from veritas.service import create_experiment, preregister, verify_experiment


def test_run_must_match_plan(sample_csv, tmp_path):
    plan = preregister(sample_csv, 10, 30, hypothesis="trend following beats cash")
    assert plan["kind"] == "preregistration"
    record, _ = create_experiment(sample_csv, 10, 30, prereg_id=plan["id"])
    assert record["prereg_id"] == plan["id"]
    res = verify_experiment(record["id"])
    assert res["verified"] and res["prereg"]["matches"]

    with pytest.raises(ValueError):
        create_experiment(sample_csv, 12, 30, prereg_id=plan["id"])
    other = write_sample_prices(tmp_path / "other.csv", seed=5)
    with pytest.raises(ValueError):
        create_experiment(other, 10, 30, prereg_id=plan["id"])


def test_plan_verifies_and_bad_plan_id(sample_csv):
    plan = preregister(sample_csv, 10, 30)
    assert verify_experiment(plan["id"])["verified"]
    with pytest.raises(ValueError):
        create_experiment(sample_csv, 10, 30, prereg_id=999)
    with pytest.raises(ValueError):
        preregister(sample_csv, 30, 10)


def test_plan_api_flow():
    from fastapi.testclient import TestClient
    from veritas.api import app
    c = TestClient(app)
    plan = c.post("/api/preregister", data={"fast": 10, "slow": 30, "hypothesis": "x"}).json()
    ok = c.post("/api/register", data={"fast": 10, "slow": 30, "prereg_id": plan["id"]})
    assert ok.status_code == 200
    bad = c.post("/api/register", data={"fast": 11, "slow": 30, "prereg_id": plan["id"]})
    assert bad.status_code == 400 and "does not match" in bad.json()["detail"]
    rows = c.get("/experiments").json()
    assert {r["kind"] for r in rows} == {"preregistration", "experiment"}

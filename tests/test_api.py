from fastapi.testclient import TestClient

from veritas.api import app

client = TestClient(app)
H = "a" * 64


def test_health_and_ui():
    assert client.get("/health").json()["status"] == "ok"
    page = client.get("/")
    assert page.status_code == 200 and "Veritas" in page.text
    assert client.get("/static/app.js").status_code == 200


def test_run_and_register_and_recompute():
    run = client.post("/api/run", data={"fast": 10, "slow": 30})
    assert run.status_code == 200 and len(run.json()["hashes"]["report_hash"]) == 64
    assert client.get("/experiments").json() == []
    reg = client.post("/api/register", data={"fast": 10, "slow": 30}).json()
    assert reg["record"]["id"] == 1 and reg["hashes"] == run.json()["hashes"]
    assert client.post("/api/experiments/1/recompute").json()["verified"] is True


def test_upload_and_bad_input():
    csv = "date,close\n" + "\n".join(f"2024-01-{d:02d},{100 + d}" for d in range(1, 29)) + "\n"
    ok = client.post("/api/run", data={"fast": 2, "slow": 5}, files={"file": ("p.csv", csv, "text/csv")})
    assert ok.status_code == 200
    bad = client.post("/api/run", data={"fast": 50, "slow": 20})
    assert bad.status_code == 400
    junk = client.post("/api/run", files={"file": ("x.csv", "hello", "text/csv")})
    assert junk.status_code == 400


def test_hash_api():
    body = {"name": "x", "code_hash": H, "dataset_hash": H, "config_hash": H, "report_hash": H}
    rec = client.post("/experiments", json=body).json()
    assert client.get(f"/experiments/{rec['id']}").status_code == 200
    result = client.post(f"/experiments/{rec['id']}/verify", json={k: H for k in body if k != "name"}).json()
    assert result["hashes_match"] and not result["verified"]
    assert client.get("/experiments/999").status_code == 404
    assert client.post("/experiments", json={**body, "code_hash": "zz"}).status_code == 422

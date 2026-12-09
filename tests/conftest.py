import pytest
from veritas.sample import write_sample_prices


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """Every test gets its own empty data directory."""
    monkeypatch.setenv("VERITAS_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


@pytest.fixture
def sample_csv(tmp_path):
    return write_sample_prices(tmp_path / "prices.csv")

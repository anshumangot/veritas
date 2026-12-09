import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from veritas.config import data_dir  # noqa: E402
from veritas.sample import write_sample_prices  # noqa: E402

out = write_sample_prices(data_dir() / "sample_prices.csv")
print(f"Wrote {out} (synthetic prices)")

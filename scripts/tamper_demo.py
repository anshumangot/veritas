import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["VERITAS_DATA_DIR"] = tempfile.mkdtemp(prefix="veritas_demo_")

from veritas.config import data_dir
from veritas.registry import LocalRegistry
from veritas.sample import write_sample_prices
from veritas.service import create_experiment, preregister, verify_experiment


def show(label, ok):
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}")


csv = write_sample_prices(data_dir() / "prices.csv")
print("1. Lock the plan before running anything")
plan = preregister(csv, 20, 50, hypothesis="20/50 crossover beats holding cash")
print(f"   plan #{plan['id']} locked")

print("2. Run the experiment against that plan")
record, report = create_experiment(csv, 20, 50, prereg_id=plan["id"])
print(f"   experiment #{record['id']} sharpe={report['sharpe_ratio']:.2f}")

print("3. Honest verification")
res = verify_experiment(record["id"])
show("everything matches", res["verified"])

print("4. Someone tries to change a parameter after seeing results")
try:
    create_experiment(csv, 21, 50, prereg_id=plan["id"])
    show("parameter change was rejected", False)
except ValueError:
    show("parameter change was rejected", True)

print("5. Someone adds a row to the archived dataset")
data = Path(record["dataset_file"])
original = data.read_text()
data.write_text(original + "2030-01-01,999\n")
res = verify_experiment(record["id"])
show("tampered data detected", not res["verified"] and not res["checks"]["dataset_hash"])
data.write_text(original)

print("6. Someone edits a number in the registry file")
registry_file = data_dir() / "registry.json"
text = registry_file.read_text()
registry_file.write_text(text.replace(f'"sharpe_ratio": {report["sharpe_ratio"]}', '"sharpe_ratio": 9.99'))
chain = LocalRegistry().check_chain()
show(f"chain broken at record #{chain['broken_at']}: {chain['reason']}", not chain["ok"])
registry_file.write_text(text)

print("7. Restore everything")
show("verified again", verify_experiment(record["id"])["verified"])

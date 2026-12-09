"""Local development registry (JSON file). On-chain registration lives in blockchain/."""
from __future__ import annotations
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from .config import data_dir

FIELDS = ("code_hash", "dataset_hash", "config_hash", "report_hash")
_LOCK = threading.Lock()


class LocalRegistry:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else data_dir() / "registry.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def _read(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Registry file {self.path} is corrupted: {exc}") from exc

    def _write(self, records: list) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: never leaves a half-written file

    def register(self, record: dict) -> dict:
        with _LOCK:
            records = self._read()
            record = dict(record)
            record["id"] = max((r["id"] for r in records), default=0) + 1
            record["registered_at"] = datetime.now(timezone.utc).isoformat()
            records.append(record)
            self._write(records)
        return record

    def list(self) -> list:
        return sorted(self._read(), key=lambda r: r["id"], reverse=True)

    def get(self, experiment_id: int):
        return next((r for r in self._read() if r["id"] == experiment_id), None)

    def verify(self, experiment_id: int, supplied: dict) -> dict:
        record = self.get(experiment_id)
        if record is None:
            raise KeyError(experiment_id)
        checks = {f: supplied.get(f) == record[f] for f in FIELDS}
        return {"experiment_id": experiment_id, "verified": all(checks.values()), "checks": checks}

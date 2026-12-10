"""hash helpers"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return sha256_bytes(encoded)


def source_tree_hash(root: str | Path) -> str:
    """hash of every .py file under root, line endings normalised (this is the code_hash)"""
    root = Path(root)
    entries = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts or ".venv" in path.parts:
            continue
        # \r\n vs \n would give different hashes on windows and linux
        data = path.read_bytes().replace(b"\r\n", b"\n")
        entries.append((path.relative_to(root).as_posix(), sha256_bytes(data)))
    return canonical_json_hash(entries)

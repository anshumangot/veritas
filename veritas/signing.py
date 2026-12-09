"""Ed25519 signing of registry records. The private key never leaves data/signing_key.hex."""
from __future__ import annotations
import os

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .config import data_dir

_RAW = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)


def _private_key() -> Ed25519PrivateKey:
    path = data_dir() / "signing_key.hex"
    if not path.exists():
        key = Ed25519PrivateKey.generate()
        raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                serialization.NoEncryption())
        path.write_text(raw.hex())
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return key
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(path.read_text().strip()))


def public_key_hex() -> str:
    return _private_key().public_key().public_bytes(**_RAW).hex()


def sign(message_hex: str) -> tuple[str, str]:
    """Return (signature_hex, public_key_hex) for a hex digest."""
    key = _private_key()
    return key.sign(bytes.fromhex(message_hex)).hex(), key.public_key().public_bytes(**_RAW).hex()


def verify_signature(public_key: str, signature: str, message_hex: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(
            bytes.fromhex(signature), bytes.fromhex(message_hex))
        return True
    except (InvalidSignature, ValueError):
        return False

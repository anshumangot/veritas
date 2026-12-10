"""write hashes to the contract and check them (web3)"""
from __future__ import annotations
import json
import os
from pathlib import Path

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from web3 import Web3

from .config import PROJECT_ROOT, data_dir
from .registry import FIELDS

ABI = json.loads((Path(__file__).parent / "registry_abi.json").read_text())


def _b32(hex_hash: str) -> bytes:
    return bytes.fromhex(hex_hash)


class ChainAnchor:
    def __init__(self, w3: Web3, address: str, account: str | None = None, private_key: str | None = None):
        self.w3 = w3
        self.contract = w3.eth.contract(address=w3.to_checksum_address(address), abi=ABI)
        self.private_key = private_key
        self.account = w3.eth.account.from_key(private_key).address if private_key else account

    def anchor(self, record: dict) -> dict:
        fn = self.contract.functions.registerExperiment(*[_b32(record[k]) for k in FIELDS], 1)
        if self.private_key:
            tx = fn.build_transaction({"from": self.account,
                                       "nonce": self.w3.eth.get_transaction_count(self.account)})
            signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        else:
            tx_hash = fn.transact({"from": self.account})
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        event = self.contract.events.ExperimentRegistered().process_receipt(receipt)[0]
        return {
            "experiment_id": record["id"],
            "onchain_id": int(event["args"]["experimentId"]),
            "tx_hash": tx_hash.hex(),
            "block": receipt["blockNumber"],
            "contract": self.contract.address,
            "chain_id": self.w3.eth.chain_id,
        }

    def matches(self, onchain_id: int, hashes: dict) -> bool:
        return bool(self.contract.functions.verifyHashes(onchain_id, *[_b32(hashes[k]) for k in FIELDS]).call())


def from_env() -> ChainAnchor | None:
    """None if the env vars aren't set"""
    rpc = os.environ.get("VERITAS_RPC_URL")
    key = os.environ.get("VERITAS_PRIVATE_KEY")
    address = os.environ.get("VERITAS_CONTRACT")
    if not address:
        deployed = PROJECT_ROOT / "blockchain" / "deployments" / "localhost.json"
        if deployed.exists():
            address = json.loads(deployed.read_text()).get("address")
    if not (rpc and key and address):
        return None
    from web3 import Web3
    return ChainAnchor(Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 10})), address, private_key=key)


def _anchors_path() -> Path:
    return data_dir() / "anchors.json"


def load_anchors() -> dict:
    path = _anchors_path()
    if not path.exists():
        return {}
    return {a["experiment_id"]: a for a in json.loads(path.read_text())}


def save_anchor(anchor: dict) -> None:
    items = list(load_anchors().values()) + [anchor]
    _anchors_path().write_text(json.dumps(items, indent=2))

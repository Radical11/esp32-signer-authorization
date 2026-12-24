"""Loads config/policy.json and config/test_key.json."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from eth_keys import keys
from eth_utils import to_canonical_address, to_checksum_address

from . import REPO_ROOT

CONFIG_DIR = REPO_ROOT / "config"


@dataclass(frozen=True)
class Policy:
    chain_id: int
    allowlist: tuple[bytes, ...]  # 20-byte addresses
    max_value_wei: int
    max_fee_wei: int | None  # fee-exposure bound; None = no bound configured

    def summary(self) -> dict:
        return {
            "chain_id": self.chain_id,
            "allow": [to_checksum_address(a) for a in self.allowlist],
            "max_value_wei": str(self.max_value_wei),
            "max_fee_wei": None if self.max_fee_wei is None else str(self.max_fee_wei),
        }

    @property
    def policy_id(self) -> str:
        """Short fingerprint of the policy values, compiled into the firmware and checked by the host."""
        canon = json.dumps(self.summary(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canon.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class TestKey:
    private_key: bytes
    address: bytes

    @property
    def checksum_address(self) -> str:
        return to_checksum_address(self.address)


def load_policy(path: Path | None = None) -> Policy:
    d = json.loads((path or CONFIG_DIR / "policy.json").read_text())
    fee = d.get("max_fee_wei")
    return Policy(
        chain_id=int(d["chain_id"]),
        allowlist=tuple(to_canonical_address(a) for a in d["allowlist"]),
        max_value_wei=int(d["max_value_wei"]),
        max_fee_wei=None if fee is None else int(fee),
    )


def load_test_key(path: Path | None = None) -> TestKey:
    d = json.loads((path or CONFIG_DIR / "test_key.json").read_text())
    priv = bytes.fromhex(d["private_key"].removeprefix("0x"))
    derived = keys.PrivateKey(priv).public_key.to_canonical_address()
    if derived != to_canonical_address(d["address"]):
        raise ValueError("config/test_key.json: address does not match private_key")
    return TestKey(private_key=priv, address=derived)

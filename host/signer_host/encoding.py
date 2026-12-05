"""Minimal RLP + EIP-1559 encoder, plus raw building blocks for malformed inputs.

The well-formed path is cross-checked against the `rlp` package and eth_account
in host/tests/test_encoding.py. The raw helpers deliberately allow producing
non-canonical encodings for negative test cases.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Sequence, Union

TX_TYPE_1559 = 0x02

RLPItem = Union[bytes, int, Sequence["RLPItem"]]


# ----------------------------------------------------------------- canonical --
def int_to_min_bytes(n: int) -> bytes:
    if n < 0:
        raise ValueError("negative integer")
    return b"" if n == 0 else n.to_bytes((n.bit_length() + 7) // 8, "big")


def _length_header(length: int, short_base: int) -> bytes:
    if length < 56:
        return bytes([short_base + length])
    ll = int_to_min_bytes(length)
    return bytes([short_base + 55 + len(ll)]) + ll


def encode_bytes(b: bytes) -> bytes:
    if len(b) == 1 and b[0] < 0x80:
        return b
    return _length_header(len(b), 0x80) + b


def encode_list_payload(payload: bytes) -> bytes:
    """Wraps already-encoded items in a canonical list header."""
    return _length_header(len(payload), 0xC0) + payload


def encode(item: RLPItem) -> bytes:
    if isinstance(item, int):
        return encode_bytes(int_to_min_bytes(item))
    if isinstance(item, (bytes, bytearray)):
        return encode_bytes(bytes(item))
    return encode_list_payload(b"".join(encode(x) for x in item))


# ------------------------------------------------------------------ EIP-1559 --
@dataclass(frozen=True)
class Tx1559:
    chain_id: int
    nonce: int
    max_priority_fee_per_gas: int
    max_fee_per_gas: int
    gas: int
    to: bytes  # 20 bytes, or b"" for contract creation
    value: int
    data: bytes = b""
    access_list: tuple = field(default_factory=tuple)  # ((addr20, (slot32, ...)), ...)

    def with_(self, **kw) -> "Tx1559":
        return replace(self, **kw)

    def items(self) -> list:
        acl = [[a, list(slots)] for a, slots in self.access_list]
        return [
            self.chain_id,
            self.nonce,
            self.max_priority_fee_per_gas,
            self.max_fee_per_gas,
            self.gas,
            self.to,
            self.value,
            self.data,
            acl,
        ]

    def unsigned(self) -> bytes:
        """0x02 || rlp([...9 fields]) - the exact bytes the device signs."""
        return bytes([TX_TYPE_1559]) + encode(self.items())

    def signed(self, y_parity: int, r: int, s: int) -> bytes:
        return bytes([TX_TYPE_1559]) + encode(self.items() + [y_parity, r, s])

    def to_eth_account_dict(self) -> dict:
        from eth_utils import to_checksum_address

        return {
            "type": 2,
            "chainId": self.chain_id,
            "nonce": self.nonce,
            "maxPriorityFeePerGas": self.max_priority_fee_per_gas,
            "maxFeePerGas": self.max_fee_per_gas,
            "gas": self.gas,
            "to": to_checksum_address(self.to) if self.to else b"",
            "value": self.value,
            "data": self.data,
            "accessList": [
                {"address": to_checksum_address(a), "storageKeys": ["0x" + s.hex() for s in slots]}
                for a, slots in self.access_list
            ],
        }


# ------------------------------------------------- raw / non-canonical parts --
def raw_short_string(payload: bytes) -> bytes:
    """Short-form string header even when canonical form differs (e.g. 0x81 0x05)."""
    assert len(payload) < 56
    return bytes([0x80 + len(payload)]) + payload


def raw_long_string(payload: bytes, length_bytes: bytes | None = None) -> bytes:
    """Long-form string header; `length_bytes` may be non-canonical (leading 0, < 56)."""
    lb = length_bytes if length_bytes is not None else int_to_min_bytes(len(payload))
    return bytes([0xB7 + len(lb)]) + lb + payload


def raw_long_list(payload: bytes, length_bytes: bytes | None = None) -> bytes:
    lb = length_bytes if length_bytes is not None else int_to_min_bytes(len(payload))
    return bytes([0xF7 + len(lb)]) + lb + payload


def encoded_items(tx: Tx1559) -> list[bytes]:
    """The 9 canonical item encodings of `tx`, for per-field tampering."""
    return [encode(x) for x in tx.items()]


def assemble(items: Sequence[bytes], type_byte: int = TX_TYPE_1559) -> bytes:
    """type byte || canonical list header || concatenated (possibly raw) items."""
    return bytes([type_byte]) + encode_list_payload(b"".join(items))

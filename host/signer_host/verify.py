"""Independent verification of device signatures.

Three checks, none of which trusts the device:
  1. recover: keccak256(exact bytes sent) + (v, r, s) recovers the device address
  2. low_s:   s <= n/2 (EIP-2)
  3. deterministic: eth_keys (RFC6979) signs the same digest with the same test
     key and produces a byte-identical (v, r, s)
Plus, when the bytes are an in-scope EIP-1559 transaction, eth_account parses
the assembled signed transaction and recovers the same sender.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eth_keys import keys
from eth_utils import keccak

SECP256K1_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


@dataclass
class Verification:
    ok: bool
    checks: dict = field(default_factory=dict)
    detail: str = ""


def verify(raw: bytes, resp: dict, expected_address: bytes, test_priv: bytes | None) -> Verification:
    checks: dict[str, bool] = {}
    try:
        v = int(resp["v"])
        r = int(resp["r"], 16)
        s = int(resp["s"], 16)
    except (KeyError, ValueError) as e:
        return Verification(False, {}, f"missing/invalid signature fields: {e}")

    digest = keccak(raw)
    checks["digest"] = resp.get("digest", digest.hex()) == digest.hex()
    try:
        sig = keys.Signature(vrs=(v, r, s))
        recovered = sig.recover_public_key_from_msg_hash(digest).to_canonical_address()
        checks["recover"] = recovered == expected_address
    except Exception as e:  # invalid v/r/s
        checks["recover"] = False
        return Verification(False, checks, f"recover failed: {e}")
    checks["low_s"] = 0 < s <= SECP256K1_N // 2

    if test_priv is not None:
        ref = keys.PrivateKey(test_priv).sign_msg_hash(digest)
        checks["deterministic"] = (ref.v, ref.r, ref.s) == (v, r, s)

    tx_check = _eth_account_check(raw, v, r, s, expected_address)
    if tx_check is not None:
        checks["eth_account"] = tx_check

    ok = all(checks.values())
    return Verification(ok, checks, "" if ok else "failed: " + ",".join(k for k, x in checks.items() if not x))


def _eth_account_check(raw: bytes, v: int, r: int, s: int, expected: bytes) -> bool | None:
    """Assemble the signed tx and let eth_account recover the sender (in-scope txs only)."""
    from eth_account import Account

    from . import encoding
    from .codes import Reason
    from .reference import decode_item, parse_reason

    reason, _ = parse_reason(raw)
    if reason != Reason.NONE:
        return None
    outer, _ = decode_item(raw, 1, len(raw))  # the 9 encoded fields, untouched
    signed = bytes([2]) + encoding.encode_list_payload(
        outer.payload + encoding.encode(v) + encoding.encode(r) + encoding.encode(s)
    )
    try:
        sender = Account.recover_transaction(signed)
    except Exception:
        return False
    return bytes.fromhex(sender[2:]) == expected

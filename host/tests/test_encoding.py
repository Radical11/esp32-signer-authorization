"""Our encoder must agree with the `rlp` package and with eth_account."""

import random

import pytest
import rlp
from eth_account import Account
from eth_account.typed_transactions import TypedTransaction
from eth_utils import keccak

from signer_host import encoding as enc
from signer_host.config import load_policy, load_test_key

GWEI = 10**9


@pytest.mark.parametrize("item", [
    b"", b"\x00", b"\x7f", b"\x80", b"a" * 55, b"a" * 56, b"a" * 1024,
    [], [b""], [[], [[]]], [b"a" * 60, [b"b" * 3]],
])
def test_rlp_matches_reference_package(item):
    assert enc.encode(item) == rlp.encode(item)


@pytest.mark.parametrize("n", [0, 1, 127, 128, 255, 256, 2**64 - 1, 2**256 - 1])
def test_int_encoding(n):
    assert enc.encode(n) == rlp.encode(n)


def _random_txs(k=25):
    pol = load_policy()
    rng = random.Random(7)
    for _ in range(k):
        yield enc.Tx1559(
            chain_id=rng.choice([1, pol.chain_id, 2**40]), nonce=rng.randint(0, 2**64 - 1),
            max_priority_fee_per_gas=rng.randint(0, 10 * GWEI), max_fee_per_gas=rng.randint(0, 500 * GWEI),
            gas=rng.randint(21000, 30_000_000), to=bytes(rng.randrange(256) for _ in range(20)),
            value=rng.randint(0, 10**21),
        )


def test_signing_hash_matches_eth_account():
    for tx in _random_txs():
        expected = TypedTransaction.from_dict(tx.to_eth_account_dict()).hash()
        assert keccak(tx.unsigned()) == expected


def test_signed_serialization_matches_eth_account():
    key = load_test_key()
    for tx in _random_txs(10):
        signed = Account.sign_transaction(tx.to_eth_account_dict(), key.private_key)
        sig_v, sig_r, sig_s = signed.v, signed.r, signed.s
        assert tx.signed(sig_v, sig_r, sig_s) == bytes(signed.raw_transaction)

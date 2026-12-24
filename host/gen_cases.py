"""Generates the evaluation corpus: testcases/cases.jsonl.

    python host/gen_cases.py [--fuzz 300] [--seed 291]

Every hand-written case states the reason it is *intended* to trigger under
Model 1 (m1_nofee); the generator asserts that the reference oracle agrees, so
the corpus checks the oracle and the oracle checks the corpus. Fuzz cases
(seeded mutations) take their expected outcome from the oracle alone. Each case
records the expected outcome under every configuration in reference.CONFIGS.

Categories are defined against the Model 1 policy:

Categories
  permitted    in scope and allowed by the policy           -> SIGNED
  fee_risk     allowed by the base policy but with an extreme fee
               (shows what the base policy does not cover)
  disallowed   in scope but violating chain/recipient/value -> REJECTED_POLICY
  malformed    invalid or non-canonical encodings           -> MALFORMED
  unsupported  valid but outside scope (other tx types, calldata, ...)
  fuzz         seeded random mutations of valid requests
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eth_utils import keccak  # noqa: E402

from signer_host import REPO_ROOT  # noqa: E402
from signer_host import encoding as enc  # noqa: E402
from signer_host.codes import MAX_TX_BYTES, Reason  # noqa: E402
from signer_host.config import load_policy  # noqa: E402
from signer_host.reference import CONFIGS, DEFAULT_CONFIG, classify  # noqa: E402

GWEI = 10**9
ETH = 10**18
OUT = REPO_ROOT / "testcases" / "cases.jsonl"


def addr(name: str) -> bytes:
    return keccak(name.encode())[12:]


def flip_bit(b: bytes, byte_i: int, bit: int) -> bytes:
    x = bytearray(b)
    x[byte_i] ^= 1 << bit
    return bytes(x)


class Corpus:
    def __init__(self, policy, seed: int = 0):
        self.policy = policy
        self.seed = seed
        self.cases: list[dict] = []
        self.ids: set[str] = set()

    def add(self, cid: str, category: str, intended: Reason | None, raw: bytes, desc: str) -> None:
        assert cid not in self.ids, cid
        self.ids.add(cid)
        expected = {}
        for name in CONFIGS:
            st, r = classify(raw, self.policy, name)
            expected[name] = {"status": st.name, "reason": r.name}
        got = expected[DEFAULT_CONFIG]["reason"]
        if intended is not None and got != intended.name:
            raise AssertionError(f"{cid}: intended {intended.name}, oracle says {got}")
        self.cases.append({
            "id": cid,
            "category": category,
            "description": desc,
            "provenance": f"gen_cases.py fuzz seed={self.seed}" if category == "fuzz" else "gen_cases.py hand-written",
            "len": len(raw),
            "hex": raw.hex(),
            "expected": expected,
        })


def build(policy, n_fuzz: int, seed: int) -> Corpus:
    c = Corpus(policy, seed)
    A, B, C = policy.allowlist[:3]
    X = addr("attacker-X")
    base = enc.Tx1559(
        chain_id=policy.chain_id, nonce=7, max_priority_fee_per_gas=1 * GWEI,
        max_fee_per_gas=30 * GWEI, gas=21000, to=A, value=5 * 10**16,
    )
    MAX = policy.max_value_wei
    ok = Reason.NONE

    # ---------------------------------------------------------- permitted --
    for i, r in enumerate((A, B, C)):
        c.add(f"P-recipient-{i}", "permitted", ok, base.with_(to=r).unsigned(), f"allowlisted recipient #{i}")
    for name, v in [("zero", 0), ("one-wei", 1), ("max-minus-1", MAX - 1), ("max", MAX), ("half", MAX // 2)]:
        c.add(f"P-value-{name}", "permitted", ok, base.with_(value=v).unsigned(), f"value = {v} wei (boundary)")
    for name, n in [("0", 0), ("1", 1), ("127", 127), ("128", 128), ("u64max", 2**64 - 1)]:
        c.add(f"P-nonce-{name}", "permitted", ok, base.with_(nonce=n).unsigned(), f"nonce = {n}")
    for name, g in [("1", 1), ("21000", 21000), ("30M", 30_000_000)]:
        c.add(f"P-gas-{name}", "permitted", ok, base.with_(gas=g).unsigned(), f"gasLimit = {g}")
    c.add("P-tip-zero", "permitted", ok, base.with_(max_priority_fee_per_gas=0).unsigned(), "zero priority fee")
    c.add("P-fees-zero", "permitted", ok,
          base.with_(max_priority_fee_per_gas=0, max_fee_per_gas=0).unsigned(), "zero fees")
    rng = random.Random(seed)
    for i in range(20):
        t = base.with_(
            to=rng.choice((A, B, C)), value=rng.randint(0, MAX), nonce=rng.randint(0, 10_000),
            gas=rng.randint(21000, 100_000), max_priority_fee_per_gas=rng.randint(0, 5 * GWEI),
            max_fee_per_gas=rng.randint(5 * GWEI, 200 * GWEI),
        )
        c.add(f"P-random-{i:02d}", "permitted", ok, t.unsigned(), "random in-policy transfer")

    # ----------------------------------------------------------- fee risk --
    fee_reason = None  # depends on whether policy.max_fee_wei is set
    c.add("F-maxfee-1e6-gwei", "fee_risk", fee_reason,
          base.with_(max_fee_per_gas=10**6 * GWEI, gas=30_000_000).unsigned(),
          "allowed recipient/value but fee cap of 30,000 ETH")
    c.add("F-maxfee-u256", "fee_risk", fee_reason,
          base.with_(max_fee_per_gas=2**256 - 1, max_priority_fee_per_gas=2**256 - 1).unsigned(),
          "maximum possible fee fields")
    c.add("F-gas-u64max", "fee_risk", fee_reason,
          base.with_(gas=2**64 - 1, max_fee_per_gas=100 * GWEI).unsigned(), "gasLimit 2^64-1")

    # --------------------------------------------------------- disallowed --
    for name, ch in [("mainnet", 1), ("plus-1", policy.chain_id + 1), ("minus-1", policy.chain_id - 1),
                     ("zero", 0), ("high-bits", policy.chain_id + 2**64), ("u256max", 2**256 - 1)]:
        c.add(f"D-chain-{name}", "disallowed", Reason.CHAIN_ID, base.with_(chain_id=ch).unsigned(),
              f"chainId = {ch}")
    c.add("D-to-attacker", "disallowed", Reason.RECIPIENT, base.with_(to=X).unsigned(), "unknown recipient")
    for bi, bit in [(0, 0), (0, 7), (10, 3), (19, 0), (19, 7)]:
        c.add(f"D-to-bitflip-b{bi}-{bit}", "disallowed", Reason.RECIPIENT,
              base.with_(to=flip_bit(A, bi, bit)).unsigned(), f"allowlisted address with bit {bit} of byte {bi} flipped")
    c.add("D-to-zero-address", "disallowed", Reason.RECIPIENT, base.with_(to=bytes(20)).unsigned(), "0x000..0")
    c.add("D-to-ff-address", "disallowed", Reason.RECIPIENT, base.with_(to=b"\xff" * 20).unsigned(), "0xfff..f")
    for name, v in [("max-plus-1", MAX + 1), ("2x-max", 2 * MAX), ("1-eth", ETH), ("1000-eth", 1000 * ETH),
                    ("2^255", 2**255), ("u256max", 2**256 - 1)]:
        c.add(f"D-value-{name}", "disallowed", Reason.VALUE_EXCEEDS_MAX, base.with_(value=v).unsigned(),
              f"value = {v} wei")
    c.add("D-combo-chain-and-to", "disallowed", Reason.CHAIN_ID, base.with_(chain_id=1, to=X).unsigned(),
          "wrong chain and recipient: chain is checked first")
    c.add("D-combo-to-and-value", "disallowed", Reason.RECIPIENT, base.with_(to=X, value=ETH).unsigned(),
          "wrong recipient and value: recipient is checked first")

    # ---------------------------------------------------------- malformed --
    good = base.unsigned()
    items = enc.encoded_items(base)
    M = "malformed"
    c.add("M-empty", M, Reason.EMPTY, b"", "zero-length request")
    c.add("M-too-long", M, Reason.TOO_LONG, b"\x02" + b"\x00" * MAX_TX_BYTES, f"{MAX_TX_BYTES + 1} bytes")
    for b0 in (0x80, 0x9F, 0xBF):
        c.add(f"M-envelope-{b0:02x}", M, Reason.BAD_ENVELOPE, bytes([b0]) + good[1:], f"first byte 0x{b0:02x}")
    c.add("M-type-only", M, Reason.TRUNCATED, b"\x02", "type byte only")
    for cut in (1, 2, 10, len(good) // 2, len(good) - 2):
        c.add(f"M-truncated-minus-{cut}", M, Reason.TRUNCATED, good[:-cut], f"last {cut} bytes removed")
    c.add("M-trailing-1", M, Reason.TRAILING_BYTES, good + b"\x00", "one extra byte")
    c.add("M-trailing-sig", M, Reason.TRAILING_BYTES, good + enc.encode([1, 2, 3]), "extra RLP list appended")
    c.add("M-not-a-list", M, Reason.NOT_A_LIST, b"\x02" + enc.encode(b"\x01" * 40), "payload is a byte string")
    c.add("M-not-a-list-int", M, Reason.NOT_A_LIST, b"\x02\x05", "payload is a single byte")
    payload = b"".join(items)
    assert len(payload) < 56
    c.add("M-outer-long-form-short", M, Reason.NONCANONICAL_LENGTH,
          b"\x02" + enc.raw_long_list(payload, bytes([len(payload)])), "list length < 56 in long form")
    c.add("M-outer-len-leading-zero", M, Reason.NONCANONICAL_LENGTH,
          b"\x02" + enc.raw_long_list(payload, b"\x00" + bytes([len(payload)])), "length bytes start with 0x00")
    c.add("M-outer-len-header-cut", M, Reason.TRUNCATED, b"\x02\xf9\x01", "long-form header missing a length byte")
    c.add("M-outer-len-huge", M, Reason.TRUNCATED, b"\x02\xff" + b"\x7f" + b"\xff" * 7 + payload,
          "declared length 2^63-1")
    c.add("M-fields-0", M, Reason.FIELD_COUNT, enc.assemble([]), "empty field list")
    c.add("M-fields-8", M, Reason.FIELD_COUNT, enc.assemble(items[:8]), "accessList missing")
    c.add("M-fields-10", M, Reason.FIELD_COUNT, enc.assemble(items + [enc.encode(0)]), "one extra field")
    c.add("M-already-signed", M, Reason.FIELD_COUNT, base.signed(1, 2**200, 3), "signed tx (12 fields) submitted")

    def tamper(i: int, raw_item: bytes) -> bytes:
        x = list(items)
        x[i] = raw_item
        return enc.assemble(x)

    c.add("M-nonce-zero-byte", M, Reason.NONCANONICAL_INT, tamper(1, b"\x00"), "nonce 0 encoded as 0x00")
    c.add("M-value-leading-zero", M, Reason.NONCANONICAL_INT,
          tamper(6, enc.raw_short_string(b"\x00" + enc.int_to_min_bytes(base.value))), "value with leading 0x00")
    c.add("M-chain-leading-zero", M, Reason.NONCANONICAL_INT,
          tamper(0, enc.raw_short_string(b"\x00" + enc.int_to_min_bytes(base.chain_id))), "chainId with leading 0x00")
    c.add("M-nonce-81-05", M, Reason.NONCANONICAL_SINGLE_BYTE, tamper(1, b"\x81\x05"), "0x81 0x05 instead of 0x05")
    c.add("M-value-long-form", M, Reason.NONCANONICAL_LENGTH,
          tamper(6, enc.raw_long_string(enc.int_to_min_bytes(base.value))), "8-byte value in long form")
    c.add("M-value-33-bytes", M, Reason.INT_TOO_LARGE, tamper(6, enc.encode(b"\x01" + b"\x00" * 32)), "33-byte value")
    c.add("M-gas-33-bytes", M, Reason.INT_TOO_LARGE, tamper(4, enc.encode(b"\x01" * 33)), "33-byte gasLimit")
    c.add("M-nonce-is-list", M, Reason.EXPECTED_STRING, tamper(1, b"\xc0"), "nonce encoded as a list")
    c.add("M-to-is-list", M, Reason.EXPECTED_STRING, tamper(5, enc.encode([A])), "to wrapped in a list")
    c.add("M-data-is-list", M, Reason.EXPECTED_STRING, tamper(7, b"\xc0"), "data encoded as a list")
    c.add("M-acl-is-string", M, Reason.EXPECTED_LIST, tamper(8, b"\x80"), "accessList encoded as a string")
    for n in (1, 19, 21, 32):
        c.add(f"M-to-{n}-bytes", M, Reason.BAD_ADDRESS_LENGTH, tamper(5, enc.encode(b"\x11" * n)), f"{n}-byte to")
    c.add("M-item-truncated", M, Reason.TRUNCATED, enc.assemble(items[:8] + [b"\xc5\xc0"]),
          "last item claims more bytes than the list holds")
    c.add("M-precedence-count-vs-int", M, Reason.FIELD_COUNT, enc.assemble([b"\x00"] + items[1:8]),
          "8 fields and a non-canonical int: count is checked first")
    c.add("M-precedence-addr-vs-data", M, Reason.BAD_ADDRESS_LENGTH,
          enc.assemble(items[:5] + [enc.encode(b"\x11" * 19)] + items[6:7] + [enc.encode(b"\xaa")] + items[8:]),
          "bad address and calldata: malformed beats unsupported")

    # -------------------------------------------------------- unsupported --
    U = "unsupported"
    legacy = enc.encode([7, 30 * GWEI, 21000, A, base.value, b"", policy.chain_id, 0, 0])
    c.add("U-legacy-eip155", U, Reason.TX_TYPE, legacy, "legacy (pre-2718) transaction")
    acl1 = enc.encode([policy.chain_id, 7, 30 * GWEI, 21000, A, base.value, b"", []])
    c.add("U-type1", U, Reason.TX_TYPE, b"\x01" + acl1, "EIP-2930 (type 1)")
    for t in (0x00, 0x03, 0x04, 0x7F):
        c.add(f"U-type-{t:02x}", U, Reason.TX_TYPE, bytes([t]) + good[1:], f"type byte 0x{t:02x}")
    c.add("U-type1-garbage", U, Reason.TX_TYPE, b"\x01\xff\xff", "type 1 + garbage: type is checked first")
    c.add("U-contract-creation", U, Reason.CONTRACT_CREATION, base.with_(to=b"").unsigned(), "empty to")
    c.add("U-creation-with-data", U, Reason.CONTRACT_CREATION,
          base.with_(to=b"", data=bytes.fromhex("6080604052")).unsigned(), "deploy code: creation reported first")
    erc20_transfer = bytes.fromhex("a9059cbb") + bytes(12) + X + (10**24).to_bytes(32, "big")
    c.add("U-erc20-transfer", U, Reason.HAS_DATA, base.with_(data=erc20_transfer, value=0).unsigned(),
          "ERC-20 transfer to attacker hidden in calldata to an allowlisted contract")
    erc20_approve = bytes.fromhex("095ea7b3") + bytes(12) + X + (2**256 - 1).to_bytes(32, "big")
    c.add("U-erc20-approve-max", U, Reason.HAS_DATA, base.with_(data=erc20_approve, value=0).unsigned(),
          "unlimited ERC-20 approval to attacker")
    c.add("U-data-1-byte", U, Reason.HAS_DATA, base.with_(data=b"\x00").unsigned(), "1-byte calldata")
    c.add("U-access-list", U, Reason.HAS_ACCESS_LIST,
          base.with_(access_list=((A, (bytes(32),)),)).unsigned(), "non-empty access list")
    c.add("U-access-list-empty-slots", U, Reason.HAS_ACCESS_LIST,
          base.with_(access_list=((B, ()),)).unsigned(), "access list entry without slots")

    # --------------------------------------------------------------- fuzz --
    seeds = [x for x in c.cases if x["category"] == "permitted"]
    for i in range(n_fuzz):
        src = bytearray(bytes.fromhex(rng.choice(seeds)["hex"]))
        op = rng.choice(["flip", "set", "insert", "delete", "truncate", "dup", "random"])
        if op == "flip":
            for _ in range(rng.randint(1, 3)):
                src[rng.randrange(len(src))] ^= 1 << rng.randrange(8)
        elif op == "set":
            src[rng.randrange(len(src))] = rng.choice([0x00, 0x7F, 0x80, 0x81, 0xB7, 0xB8, 0xBF, 0xC0, 0xF7, 0xF8, 0xFF])
        elif op == "insert":
            p = rng.randrange(len(src) + 1)
            src[p:p] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 4)))
        elif op == "delete":
            p = rng.randrange(len(src))
            del src[p : p + rng.randint(1, 4)]
        elif op == "truncate":
            src = src[: rng.randrange(len(src))]
        elif op == "dup":
            p = rng.randrange(len(src))
            src[p:p] = src[p : p + rng.randint(1, 8)]
        else:
            src = bytearray(rng.randrange(256) for _ in range(rng.randint(0, 120)))
            if src and rng.random() < 0.5:
                src[0] = 0x02
        c.add(f"Z-{i:03d}-{op}", "fuzz", None, bytes(src), f"seeded mutation: {op}")
    return c


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fuzz", type=int, default=300, help="number of fuzz cases (default 300)")
    ap.add_argument("--seed", type=int, default=291)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()

    corpus = build(load_policy(), a.fuzz, a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="\n") as f:
        for case in corpus.cases:
            f.write(json.dumps(case) + "\n")

    from collections import Counter

    cats = Counter(x["category"] for x in corpus.cases)
    outs = Counter((x["category"], x["expected"][DEFAULT_CONFIG]["status"]) for x in corpus.cases)
    print(f"wrote {len(corpus.cases)} cases to {a.out}  (outcomes under {DEFAULT_CONFIG})")
    for cat, n in cats.items():
        detail = ", ".join(f"{st}={k}" for (cc, st), k in sorted(outs.items()) if cc == cat)
        print(f"  {cat:12s} {n:4d}   ({detail})")


if __name__ == "__main__":
    main()

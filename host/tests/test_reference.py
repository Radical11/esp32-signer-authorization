"""Oracle rules, corpus determinism and the signature verifier."""

import json

import pytest

import gen_cases
from signer_host import REPO_ROOT
from signer_host import encoding as enc
from signer_host.codes import Reason, Status
from signer_host.config import load_policy, load_test_key
from signer_host.device import SimDevice
from signer_host.reference import classify
from signer_host.verify import verify

POL = load_policy()
KEY = load_test_key()
BASE = enc.Tx1559(chain_id=POL.chain_id, nonce=1, max_priority_fee_per_gas=1, max_fee_per_gas=2,
                  gas=21000, to=POL.allowlist[0], value=1)


def test_committed_corpus_is_reproducible():
    """testcases/cases.jsonl must equal a fresh generation (same seed)."""
    fresh = gen_cases.build(POL, 300, 291).cases
    committed = [json.loads(x) for x in (REPO_ROOT / "testcases" / "cases.jsonl").read_text().splitlines()]
    assert fresh == committed


@pytest.mark.parametrize("raw,reason", [
    (BASE.unsigned(), Reason.NONE),
    (BASE.with_(value=POL.max_value_wei).unsigned(), Reason.NONE),
    (BASE.with_(value=POL.max_value_wei + 1).unsigned(), Reason.VALUE_EXCEEDS_MAX),
    (BASE.with_(chain_id=1).unsigned(), Reason.CHAIN_ID),
    (BASE.with_(to=b"\x01" * 20).unsigned(), Reason.RECIPIENT),
    (BASE.with_(data=b"\x01").unsigned(), Reason.HAS_DATA),
    (BASE.with_(to=b"").unsigned(), Reason.CONTRACT_CREATION),
    (b"", Reason.EMPTY),
    (b"\x02", Reason.TRUNCATED),
    (b"\xf8", Reason.TX_TYPE),
    (b"\x90", Reason.BAD_ENVELOPE),
    (BASE.unsigned() + b"\x00", Reason.TRAILING_BYTES),
])
def test_rules(raw, reason):
    assert classify(raw, POL)[1] == reason


def test_raw_control_signs_anything_nonempty():
    assert classify(BASE.with_(chain_id=1).unsigned(), POL, "raw")[0] == Status.SIGNED
    assert classify(b"\xff" * 5, POL, "raw")[0] == Status.SIGNED
    assert classify(b"", POL, "raw")[1] == Reason.EMPTY


@pytest.mark.parametrize("raw,reason", [
    (BASE.with_(chain_id=1).unsigned(), Reason.NONE),               # policy is not applied ...
    (BASE.with_(to=b"\x01" * 20).unsigned(), Reason.NONE),
    (BASE.with_(value=POL.max_value_wei + 1).unsigned(), Reason.NONE),
    (BASE.with_(data=b"\x01").unsigned(), Reason.HAS_DATA),         # ... but format and scope are
    (BASE.unsigned() + b"\x00", Reason.TRAILING_BYTES),
    (b"\xff" * 5, Reason.TX_TYPE),
])
def test_model0_checks_format_but_not_policy(raw, reason):
    assert classify(raw, POL, "m0")[1] == reason


def test_legacy_config_names_map_to_models():
    raw = BASE.with_(chain_id=1).unsigned()
    assert classify(raw, POL, "signonly") == classify(raw, POL, "raw")
    assert classify(raw, POL, "policy") == classify(raw, POL, "m1_nofee")


def test_corpus_records_every_config():
    from signer_host.reference import CONFIGS
    cases = [json.loads(x) for x in (REPO_ROOT / "testcases" / "cases.jsonl").read_text().splitlines()]
    assert all(set(c["expected"]) == set(CONFIGS) for c in cases)
    # Model 0 and Model 1 differ exactly on the in-scope requests the policy refuses.
    differ = {c["id"] for c in cases if c["expected"]["m0"] != c["expected"]["m1_nofee"]}
    refused = {c["id"] for c in cases if c["expected"]["m1_nofee"]["status"] == "REJECTED_POLICY"}
    assert differ == refused


def test_verify_accepts_good_and_rejects_tampered_signatures():
    dev = SimDevice(POL, KEY)
    raw = BASE.unsigned()
    resp = dev.sign(raw)
    assert resp["status"] == "SIGNED"
    v = verify(raw, resp, KEY.address, KEY.private_key)
    assert v.ok, v.detail
    assert v.checks["eth_account"] is True

    bad_s = dict(resp, s=f"{int(resp['s'], 16) ^ 1:064x}")
    assert not verify(raw, bad_s, KEY.address, KEY.private_key).ok
    other_bytes = BASE.with_(value=2).unsigned()  # signature over different bytes
    assert not verify(other_bytes, dict(resp, digest=""), KEY.address, None).checks["recover"]
    assert not verify(raw, resp, b"\x00" * 20, None).ok


def test_high_s_is_rejected():
    dev = SimDevice(POL, KEY)
    raw = BASE.unsigned()
    resp = dev.sign(raw)
    n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
    high = dict(resp, s=f"{n - int(resp['s'], 16):064x}", v=1 - resp["v"])
    v = verify(raw, high, KEY.address, None)
    assert v.checks["recover"] and not v.checks["low_s"]

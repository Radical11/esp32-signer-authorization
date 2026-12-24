"""Review demonstration: show the board's build identity, send requests, verify on the host.

    python host/demo.py --port COM6                         # P-recipient-0 and D-to-attacker
    python host/demo.py --port COM6 P-value-max D-chain-mainnet U-erc20-approve-max
    python host/demo.py --sim m0                            # rehearse without a board

For every request the script prints the decoded fields, the outcome the oracle
expects for the device's configuration, the device's decision and timings, and,
for a signature, each independent host check. A transcript is saved to
results/<timestamp>_<board>_<env>_demo/ (demo.json + demo.txt) as review evidence.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eth_utils import to_checksum_address  # noqa: E402

from run_eval import host_env  # noqa: E402
from signer_host import REPO_ROOT  # noqa: E402
from signer_host.config import load_policy, load_test_key  # noqa: E402
from signer_host.device import (build_identity, check_device_matches_config, device_config,  # noqa: E402
                                open_device)
from signer_host.reference import CONFIGS, classify, parse_reason  # noqa: E402
from signer_host.verify import verify  # noqa: E402

DEFAULT_CASES = ["P-recipient-0", "D-to-attacker"]
ETH = 10**18


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, text: str = "") -> None:
        print(text)
        self.lines.append(text)


def eth(wei: int) -> str:
    return f"{wei / ETH:.6f}".rstrip("0").rstrip(".") + " ETH"


def describe(raw: bytes) -> list[str]:
    """Human-readable fields of an in-scope request (the host's own decoding, not the device's)."""
    r, items = parse_reason(raw)
    if items is None:
        return [f"not a supported native transfer ({r.name})", f"bytes: {raw[:24].hex()}{'...' if len(raw) > 24 else ''}"]
    n = lambda i: int.from_bytes(items[i].payload, "big")  # noqa: E731
    return [f"chain {n(0)}, nonce {n(1)}, to {to_checksum_address(items[5].payload)}",
            f"value {eth(n(6))}, maxFee {n(3) / 1e9:g} gwei x gasLimit {n(4)} = fee bound {eth(n(3) * n(4))}"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*", default=DEFAULT_CASES, help="case ids from testcases/cases.jsonl")
    ap.add_argument("--port")
    ap.add_argument("--sim", choices=list(CONFIGS))
    ap.add_argument("--cases-file", type=Path, default=REPO_ROOT / "testcases" / "cases.jsonl")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "results")
    ap.add_argument("--no-save", action="store_true")
    a = ap.parse_args()

    policy, key = load_policy(), load_test_key()
    corpus = {c["id"]: c for c in map(json.loads, a.cases_file.read_text().splitlines())}
    missing = [c for c in a.cases if c not in corpus]
    if missing:
        sys.exit(f"unknown case id(s): {missing}")

    log = Log()
    dev = open_device(a.port, a.sim, policy, key)
    info = dev.info()
    config = device_config(info)
    ident = build_identity(info)
    problems = check_device_matches_config(info, policy, key)

    log("=" * 72)
    log(f"Board       {info['board']}  ({info.get('chip', 'simulated')} rev {info.get('chip_rev', '-')}, "
        f"{info.get('cpu_mhz', '-')} MHz)")
    log(f"Build       {info['env']}  ->  configuration {config}: {CONFIGS[config].description}")
    log(f"Firmware    {info.get('fw')}  git {info.get('git')}  ELF SHA-256 {str(info.get('elf_sha256'))[:16]}...")
    match = {True: "matches the local build", False: "DIFFERS from the local build",
             None: "no local build to compare"}[ident["local_build_match"]]
    log(f"            image {match}")
    log(f"Signer key  {info['address']}  (public test key - never fund it)")
    pol = info.get("policy")
    if pol:
        log(f"Policy      id {pol.get('id')}  chain {pol['chain_id']}  max value {eth(int(pol['max_value_wei']))}  "
            f"fee cap {'on' if info.get('fee_cap') else 'off'}  allowlist {len(pol['allow'])}")
    else:
        log("Policy      not applied in this configuration")
    log(f"Config check {'OK' if not problems else 'FAILED: ' + '; '.join(problems)}")
    if problems:
        sys.exit(1)

    records = []
    for cid in a.cases:
        case = corpus[cid]
        raw = bytes.fromhex(case["hex"])
        exp_status, exp_reason = classify(raw, policy, config)
        log("-" * 72)
        log(f"Request {cid} [{case['category']}]: {case['description']}")
        for line in describe(raw):
            log(f"  {line}")
        log(f"  expected under {config}: {exp_status.name} / {exp_reason.name}")
        resp = dev.sign(raw, timeout=60 if info.get("approval") else None)
        us = resp.get("us", {})
        log(f"  device: {resp['status']} / {resp.get('reason')}   parse {us.get('parse', 0)} us, policy "
            f"{us.get('policy', 0)} us, hash {us.get('hash', 0)} us, sign {us.get('sign', 0) / 1000:.2f} ms, "
            f"stack {resp.get('stack_peak')} B")
        ok = resp["status"] == exp_status.name and resp.get("reason") == exp_reason.name
        checks = {}
        if resp["status"] == "SIGNED":
            v = verify(raw, resp, key.address, key.private_key)
            checks = v.checks
            log(f"  signature: v={resp['v']} r={resp['r'][:16]}... s={resp['s'][:16]}...")
            names = {"digest": "digest = keccak256(exact bytes sent)", "recover": "recovers the device address",
                     "low_s": "low-s (EIP-2)", "deterministic": "equals RFC 6979 signature from eth_keys",
                     "eth_account": "eth_account parses the signed transaction and recovers the sender"}
            for k, x in v.checks.items():
                log(f"    [{'ok' if x else 'FAIL'}] {names.get(k, k)}")
            ok = ok and v.ok
        log(f"  RESULT: {'PASS' if ok else 'FAIL'}"
            f" ({'signed and verified' if resp['status'] == 'SIGNED' else 'refused, no signature returned'})")
        records.append({"case_id": cid, "category": case["category"], "hex": case["hex"],
                        "expected": {"status": exp_status.name, "reason": exp_reason.name},
                        "response": resp, "checks": checks, "pass": ok})
    dev.close()
    log("=" * 72)
    passed = sum(r["pass"] for r in records)
    log(f"{passed}/{len(records)} requests behaved as expected under {config}.")

    if not a.no_save:
        out = a.out / f"{datetime.now():%Y%m%d-%H%M%S}_{info['board']}_{info['env']}_demo"
        out.mkdir(parents=True, exist_ok=True)
        (out / "demo.json").write_text(json.dumps({"device": info, "build": ident, "config": config,
                                                   "host": host_env(), "simulated": bool(a.sim),
                                                   "requests": records}, indent=2))
        (out / "demo.txt").write_text("\n".join(log.lines) + "\n", encoding="utf-8")
        print(f"saved {out}")
    sys.exit(0 if passed == len(records) else 1)


if __name__ == "__main__":
    main()

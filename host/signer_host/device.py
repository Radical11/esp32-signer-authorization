"""Serial client for the device protocol (docs/03-protocol.md) and a simulator.

The simulator implements the same interface in Python (reference classifier +
eth_keys signing). It exists only to dry-run the host tooling without a board;
its results are labelled board="SIMULATOR" and must never be reported as
device measurements.
"""

from __future__ import annotations

import hashlib
import json
import time

from eth_keys import keys
from eth_utils import keccak, to_checksum_address

from . import REPO_ROOT
from .codes import MAX_TX_BYTES, Status
from .config import Policy, TestKey
from .reference import CONFIGS, DEFAULT_CONFIG, LEGACY_CONFIG, classify, parse_reason

PHASES = ("parse", "policy", "hash", "sign", "total")


class DeviceError(RuntimeError):
    pass


class SerialDevice:
    def __init__(self, port: str, baud: int = 115200, timeout: float = 15.0, reset: bool = False):
        import serial  # pyserial

        self.timeout = timeout
        self.ser = serial.Serial()
        self.ser.port = port
        self.ser.baudrate = baud
        self.ser.timeout = 0.2
        # Keep EN/IO0 released so opening the port does not reset a DevKit
        # (its auto-reset circuit is driven by DTR/RTS).
        self.ser.dtr = False
        self.ser.rts = False
        self.ser.open()
        if reset:
            self.hard_reset()
        self.sync()

    def hard_reset(self) -> None:
        self.ser.rts = True  # EN low
        time.sleep(0.1)
        self.ser.rts = False
        time.sleep(2.0)

    def close(self) -> None:
        self.ser.close()

    def sync(self, attempts: int = 20) -> None:
        self.ser.reset_input_buffer()
        for _ in range(attempts):
            self.ser.write(b"\nPING\n")
            deadline = time.time() + 0.5
            while time.time() < deadline:
                line = self.ser.readline().strip()
                if line.startswith(b"{") and json.loads(line).get("ok"):
                    time.sleep(0.05)
                    self.ser.reset_input_buffer()
                    return
            time.sleep(0.25)
        raise DeviceError("device did not answer PING (wrong port, or firmware not flashed?)")

    def request(self, line: str, timeout: float | None = None) -> dict:
        self.ser.write(line.encode() + b"\n")
        self.ser.flush()
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            raw = self.ser.readline().strip()
            if raw.startswith(b"{"):
                return json.loads(raw)
        raise DeviceError(f"timeout waiting for response to {line[:20]}...")

    def info(self) -> dict:
        return self.request("INFO")

    def mem(self) -> dict:
        return self.request("MEM")

    def sign(self, raw: bytes, timeout: float | None = None) -> dict:
        return self.request("SIGN " + raw.hex(), timeout)

    def bench(self, n: int, raw: bytes) -> dict:
        return self.request(f"BENCH {n} {raw.hex()}", timeout=max(self.timeout, n * 1.0))


class SimDevice:
    """Python stand-in for the firmware. No timing or memory numbers."""

    def __init__(self, policy: Policy, key: TestKey, config: str = DEFAULT_CONFIG):
        self.policy = policy
        self.key = key
        self.config = CONFIGS[config]

    def close(self) -> None:
        pass

    def info(self) -> dict:
        c = self.config
        return {
            "fw": "sim",
            "board": "SIMULATOR",
            "env": f"sim_{c.name}",
            "config": c.name,
            "model": c.model,
            "fee_cap": c.fee_cap,
            "git": "sim",
            "elf_sha256": "sim",
            "policy_enabled": c.applies_policy,
            "approval": False,
            "address": self.key.checksum_address,
            "max_tx_bytes": MAX_TX_BYTES,
            "policy": dict(self.policy.summary(), id=self.policy.policy_id) if c.applies_policy else None,
        }

    def mem(self) -> dict:
        return {}

    def sign(self, raw: bytes, timeout: float | None = None) -> dict:
        status, reason = classify(raw, self.policy, self.config.name)
        resp = {"status": status.name, "reason": reason.name, "code": int(reason), "len": len(raw),
                "us": {p: 0 for p in PHASES}, "cyc": {p: 0 for p in PHASES}, "stack_peak": 0}
        if status == Status.SIGNED:
            digest = keccak(raw)
            sig = keys.PrivateKey(self.key.private_key).sign_msg_hash(digest)
            resp.update(v=sig.v, r=f"{sig.r:064x}", s=f"{sig.s:064x}", digest=digest.hex())
        return resp

    def bench(self, n: int, raw: bytes) -> dict:
        r = self.sign(raw)
        zero = {"min": 0, "med": 0, "mean": 0, "p95": 0, "max": 0}
        return {"bench": {"n": n, "len": len(raw), "status": r["status"], "reason": r["reason"],
                          "cpu_mhz": 0, "cyc": {p: dict(zero) for p in PHASES}, "us_total": dict(zero),
                          "stack_size": 0, "stack_peak": 0, "heap_free": 0, "heap_min_free": 0}}


def open_device(port: str | None, sim: str | None, policy: Policy, key: TestKey, **kw):
    if sim:
        return SimDevice(policy, key, config=sim)
    if not port:
        raise SystemExit(f"give --port COMx (see Device Manager) or --sim {'|'.join(CONFIGS)}")
    return SerialDevice(port, **kw)


def device_config(info: dict) -> str:
    """Configuration name of a device (firmware 0.1.x only reported policy_enabled)."""
    if "config" in info:
        return info["config"]
    return LEGACY_CONFIG["policy" if info.get("policy_enabled") else "signonly"]


def check_device_matches_config(info: dict, policy: Policy, key: TestKey) -> list[str]:
    """Returns a list of problems (empty = device agrees with config/ and the oracle)."""
    problems = []
    name = device_config(info)
    cfg = CONFIGS.get(name)
    if cfg is None:
        return [f"device configuration {name!r} is not one of {list(CONFIGS)} (update host/ or re-flash)"]
    if info.get("address", "").lower() != key.checksum_address.lower():
        problems.append(f"device address {info.get('address')} != config/test_key.json {key.checksum_address}")
    if "fee_cap" in info and bool(info["fee_cap"]) != cfg.fee_cap:
        problems.append(f"device fee_cap={info['fee_cap']} but configuration {name} expects {cfg.fee_cap}")
    if cfg.applies_policy:
        dev = info.get("policy") or {}
        want = policy.summary()
        if "id" in dev and dev["id"] != policy.policy_id:
            problems.append(f"policy id {dev['id']} != config/policy.json {policy.policy_id}")
        if str(dev.get("chain_id")) != str(want["chain_id"]):
            problems.append(f"chain_id {dev.get('chain_id')} != {want['chain_id']}")
        if str(dev.get("max_value_wei")) != want["max_value_wei"]:
            problems.append(f"max_value_wei {dev.get('max_value_wei')} != {want['max_value_wei']}")
        if "id" in dev and (dev.get("max_fee_wei") or None) != want["max_fee_wei"]:
            problems.append(f"max_fee_wei {dev.get('max_fee_wei')} != {want['max_fee_wei']}")
        if [a.lower() for a in dev.get("allow", [])] != [a.lower() for a in want["allow"]]:
            problems.append("allowlist differs (re-run host/gen_policy_header.py and re-flash)")
    return problems


def build_identity(info: dict) -> dict:
    """Compares the device's ELF SHA-256 with the local build of the same env.

    match: True  - the board runs exactly firmware/.pio/build/<env>/firmware.elf
           False - it runs a different build (rebuilt or changed since flashing)
           None  - no local build, or firmware without an ELF hash (0.1.x)
    """
    dev_sha = info.get("elf_sha256")
    elf = REPO_ROOT / "firmware" / ".pio" / "build" / str(info.get("env")) / "firmware.elf"
    local = hashlib.sha256(elf.read_bytes()).hexdigest() if elf.exists() else None
    usable = dev_sha and dev_sha not in ("unknown", "sim") and len(dev_sha) >= 16
    match = None if not usable or local is None else local.startswith(dev_sha.lower())
    return {"env": info.get("env"), "config": device_config(info), "git": info.get("git"),
            "elf_sha256": dev_sha, "local_elf": str(elf.relative_to(REPO_ROOT)) if local else None,
            "local_elf_sha256": local, "local_build_match": match}


def print_identity(ident: dict) -> None:
    git = ident["git"] or "unknown (firmware 0.1.x)"
    print(f"build: env {ident['env']}  config {ident['config']}  git {git}")
    if ident["elf_sha256"]:
        state = {True: "matches the local build", False: "DOES NOT match the local build",
                 None: "no local build to compare"}[ident["local_build_match"]]
        print(f"       ELF SHA-256 {ident['elf_sha256'][:16]}...  {state}")
    if ident["git"] and ident["git"].endswith("-dirty"):
        print("NOTE: firmware was built from uncommitted changes in firmware/ or config/.")


__all__ = ["SerialDevice", "SimDevice", "open_device", "check_device_matches_config", "device_config",
           "build_identity", "print_identity", "PHASES", "DeviceError", "to_checksum_address", "parse_reason"]

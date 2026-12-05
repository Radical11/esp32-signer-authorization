"""Serial client for the device protocol (docs/03-protocol.md) and a simulator.

The simulator implements the same interface in Python (reference classifier +
eth_keys signing). It exists only to dry-run the host tooling without a board;
its results are labelled board="SIMULATOR" and must never be reported as
device measurements.
"""

from __future__ import annotations

import json
import time

from eth_keys import keys
from eth_utils import keccak, to_checksum_address

from .codes import MAX_TX_BYTES, Status
from .config import Policy, TestKey
from .reference import classify, parse_reason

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

    def __init__(self, policy: Policy, key: TestKey, policy_enabled: bool = True):
        self.policy = policy
        self.key = key
        self.policy_enabled = policy_enabled

    def close(self) -> None:
        pass

    def info(self) -> dict:
        return {
            "fw": "sim",
            "board": "SIMULATOR",
            "env": "sim_policy" if self.policy_enabled else "sim_signonly",
            "policy_enabled": self.policy_enabled,
            "approval": False,
            "address": self.key.checksum_address,
            "max_tx_bytes": MAX_TX_BYTES,
            "policy": self.policy.summary() if self.policy_enabled else None,
        }

    def mem(self) -> dict:
        return {}

    def sign(self, raw: bytes, timeout: float | None = None) -> dict:
        status, reason = classify(raw, self.policy, self.policy_enabled)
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
        return SimDevice(policy, key, policy_enabled=(sim == "policy"))
    if not port:
        raise SystemExit("give --port COMx (see Device Manager) or --sim policy|signonly")
    return SerialDevice(port, **kw)


def check_device_matches_config(info: dict, policy: Policy, key: TestKey) -> list[str]:
    """Returns a list of problems (empty = device agrees with config/)."""
    problems = []
    if info.get("address", "").lower() != key.checksum_address.lower():
        problems.append(f"device address {info.get('address')} != config/test_key.json {key.checksum_address}")
    if info.get("policy_enabled"):
        dev = info.get("policy") or {}
        want = policy.summary()
        if str(dev.get("chain_id")) != str(want["chain_id"]):
            problems.append(f"chain_id {dev.get('chain_id')} != {want['chain_id']}")
        if str(dev.get("max_value_wei")) != want["max_value_wei"]:
            problems.append(f"max_value_wei {dev.get('max_value_wei')} != {want['max_value_wei']}")
        if (dev.get("max_fee_wei") or None) != want["max_fee_wei"]:
            problems.append(f"max_fee_wei {dev.get('max_fee_wei')} != {want['max_fee_wei']}")
        if [a.lower() for a in dev.get("allow", [])] != [a.lower() for a in want["allow"]]:
            problems.append("allowlist differs (re-run host/gen_policy_header.py and re-flash)")
    return problems


__all__ = ["SerialDevice", "SimDevice", "open_device", "check_device_matches_config", "PHASES",
           "DeviceError", "to_checksum_address", "parse_reason"]

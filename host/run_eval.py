"""Runs the corpus against a device and records every decision.

    python host/run_eval.py --port COM5                 # real board
    python host/run_eval.py --port COM5 --repeat 5      # 5 timed runs per case
    python host/run_eval.py --sim m0                    # dry run of one configuration, no hardware

Output: results/<timestamp>_<board>_<env>/
    results.csv   one row per (case, repetition): expected vs observed, verification, timings
    summary.json  metrics from docs/08-measurement-method.md
    env.json      board/firmware info, host package versions, git commit
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from signer_host import REPO_ROOT  # noqa: E402
from signer_host.config import load_policy, load_test_key  # noqa: E402
from signer_host.device import (PHASES, build_identity, check_device_matches_config,  # noqa: E402
                                device_config, open_device, print_identity)
from signer_host.reference import CONFIGS  # noqa: E402
from signer_host.verify import verify  # noqa: E402

CASES = REPO_ROOT / "testcases" / "cases.jsonl"
HOST_PACKAGES = ["pyserial", "eth-account", "eth-keys", "eth-hash", "eth-utils", "rlp", "platformio"]


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        # Saved runs and generated result pages do not change what was measured.
        dirty = subprocess.run(["git", "status", "--porcelain", "--", ".", ":!results", ":!docs/results"],
                               cwd=REPO_ROOT,
                               capture_output=True, text=True).stdout.strip()
        return out + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def host_env() -> dict:
    pk = {}
    for p in HOST_PACKAGES:
        try:
            pk[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            pk[p] = None
    return {"python": platform.python_version(), "os": platform.platform(), "packages": pk,
            "git_commit": git_commit()}


def summarize(rows: list[dict]) -> dict:
    """Metrics per proposal section 6, computed on the first repetition of each case."""
    first = [r for r in rows if r["rep"] == 0]
    by_cat: dict[str, Counter] = defaultdict(Counter)
    for r in first:
        by_cat[r["category"]][r["observed_status"]] += 1

    def rate(cat: str, pred) -> dict:
        sel = [r for r in first if r["category"] == cat]
        k = sum(1 for r in sel if pred(r))
        return {"count": k, "of": len(sel), "rate": (k / len(sel)) if sel else None}

    signed_ok = lambda r: r["observed_status"] == "SIGNED" and r["verified"] == "ok"  # noqa: E731
    metrics = {
        "permitted_acceptance": rate("permitted", signed_ok),
        "false_rejection": rate("permitted", lambda r: r["observed_status"] != "SIGNED"),
        "disallowed_signed": rate("disallowed", lambda r: r["observed_status"] == "SIGNED"),
        "fee_risk_signed": rate("fee_risk", lambda r: r["observed_status"] == "SIGNED"),
        "malformed_signed": rate("malformed", lambda r: r["observed_status"] == "SIGNED"),
        "unsupported_signed": rate("unsupported", lambda r: r["observed_status"] == "SIGNED"),
        "fuzz_signed": rate("fuzz", lambda r: r["observed_status"] == "SIGNED"),
        "oracle_mismatches": sum(1 for r in first if not r["match"]),
        "verification_failures": sum(1 for r in first if r["verified"] == "FAIL"),
        "transport_errors": sum(1 for r in first if r["observed_status"] == "TRANSPORT_ERROR"),
    }

    timing: dict[str, dict] = {}
    for cat in sorted({r["category"] for r in rows}):
        sel = [r for r in rows if r["category"] == cat and r["observed_status"] != "TRANSPORT_ERROR"]
        if not sel:
            continue
        timing[cat] = {}
        for p in PHASES:
            v = sorted(int(r[f"us_{p}"]) for r in sel)
            timing[cat][p] = {"median_us": v[len(v) // 2], "p95_us": v[int((len(v) - 1) * 0.95)],
                              "max_us": v[-1], "n": len(v)}
    stack = [int(r["stack_peak"]) for r in rows if r["stack_peak"] not in ("", None)]
    return {"outcomes_by_category": {k: dict(v) for k, v in by_cat.items()}, "metrics": metrics,
            "timing_by_category": timing, "stack_peak_max": max(stack) if stack else None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", help="serial port, e.g. COM5")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--sim", choices=list(CONFIGS), help="use the Python simulator instead of a board")
    ap.add_argument("--cases", type=Path, default=CASES)
    ap.add_argument("--repeat", type=int, default=1, help="timed repetitions per case")
    ap.add_argument("--category", action="append", help="only these categories (repeatable)")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "results")
    ap.add_argument("--note", default="", help="free text stored in env.json (e.g. 'USB hub, laptop on battery')")
    a = ap.parse_args()

    policy, key = load_policy(), load_test_key()
    dev = open_device(a.port, a.sim, policy, key, baud=a.baud)
    info = dev.info()
    problems = check_device_matches_config(info, policy, key)
    if problems:
        sys.exit("device does not match config/:\n  - " + "\n  - ".join(problems))
    config = device_config(info)
    ident = build_identity(info)
    print_identity(ident)
    if info.get("approval"):
        print("NOTE: approval build - press BOOT on the board for every permitted request.")

    cases = [json.loads(line) for line in a.cases.read_text().splitlines() if line.strip()]
    if a.category:
        cases = [c for c in cases if c["category"] in a.category]

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = a.out / f"{stamp}_{info['board']}_{info['env']}"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    t0 = time.time()
    for i, case in enumerate(cases):
        raw = bytes.fromhex(case["hex"])
        exp = case["expected"][config]
        for rep in range(a.repeat):
            try:
                resp = dev.sign(raw, timeout=60 if info.get("approval") else None)
            except Exception as e:  # keep going; recorded as a transport error
                resp = {"status": "TRANSPORT_ERROR", "reason": str(e)[:60]}
            if "error" in resp:
                resp = {"status": "TRANSPORT_ERROR", "reason": resp["error"]}
            verified = ""
            checks = ""
            if resp["status"] == "SIGNED":
                v = verify(raw, resp, key.address, key.private_key)
                verified = "ok" if v.ok else "FAIL"
                checks = ";".join(f"{k}={'ok' if x else 'FAIL'}" for k, x in v.checks.items())
            row = {
                "case_id": case["id"], "category": case["category"], "rep": rep, "len": case["len"],
                "expected_status": exp["status"], "expected_reason": exp["reason"],
                "observed_status": resp["status"], "observed_reason": resp.get("reason", ""),
                "match": resp["status"] == exp["status"] and resp.get("reason") == exp["reason"],
                "verified": verified, "checks": checks, "stack_peak": resp.get("stack_peak", ""),
            }
            for p in PHASES:
                row[f"us_{p}"] = resp.get("us", {}).get(p, 0)
                row[f"cyc_{p}"] = resp.get("cyc", {}).get(p, 0)
            rows.append(row)
        if (i + 1) % 25 == 0 or i + 1 == len(cases):
            print(f"  {i + 1}/{len(cases)} cases ({time.time() - t0:.0f} s)")
    dev.close()

    with (out_dir / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summary = summarize(rows)
    summary.update(config=config, board=info["board"], env=info["env"], cases=len(cases), repeat=a.repeat)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    (out_dir / "env.json").write_text(json.dumps({
        "device": info, "build": ident, "host": host_env(), "cases_file": str(a.cases.relative_to(REPO_ROOT)),
        "started": stamp, "duration_s": round(time.time() - t0, 1), "note": a.note,
        "simulated": bool(a.sim)}, indent=2))

    m = summary["metrics"]
    fmt = lambda d: f"{d['count']}/{d['of']}" if d["of"] else "-"  # noqa: E731
    print(f"\n{info['board']} / {info['env']} ({config})  ->  {out_dir}")
    print(f"  permitted accepted+verified : {fmt(m['permitted_acceptance'])}")
    print(f"  false rejections            : {fmt(m['false_rejection'])}")
    print(f"  disallowed signed           : {fmt(m['disallowed_signed'])}")
    print(f"  fee-risk signed             : {fmt(m['fee_risk_signed'])}")
    print(f"  malformed signed            : {fmt(m['malformed_signed'])}")
    print(f"  unsupported signed          : {fmt(m['unsupported_signed'])}")
    print(f"  oracle mismatches           : {m['oracle_mismatches']}")
    print(f"  signature verify failures   : {m['verification_failures']}")
    print(f"  transport errors            : {m['transport_errors']}")
    if m["oracle_mismatches"]:
        bad = [r for r in rows if r["rep"] == 0 and not r["match"]][:10]
        for r in bad:
            print(f"    MISMATCH {r['case_id']}: expected {r['expected_status']}/{r['expected_reason']}, "
                  f"got {r['observed_status']}/{r['observed_reason']}")


if __name__ == "__main__":
    main()

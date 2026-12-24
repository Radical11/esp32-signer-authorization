"""On-device timing and stack measurement using the BENCH command.

    python host/bench.py --port COM5 [--n 200]

For each representative case the device runs the pipeline n times inside a
fresh task and reports per-phase cycle statistics, wall-time statistics and
the peak stack of that task. Serial transfer time is never included.

Output: results/<timestamp>_<board>_<env>_bench/bench.csv (+ env.json)
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_eval import host_env  # noqa: E402
from signer_host import REPO_ROOT  # noqa: E402
from signer_host.config import load_policy, load_test_key  # noqa: E402
from signer_host.device import (PHASES, build_identity, check_device_matches_config,  # noqa: E402
                                device_config, open_device, print_identity)
from signer_host.reference import CONFIGS  # noqa: E402

# Representative requests: where in the pipeline each one stops.
BENCH_CASES = [
    ("P-recipient-0", "permitted: full pipeline"),
    ("P-value-max", "permitted: boundary value"),
    ("D-chain-mainnet", "rejected at first policy check"),
    ("D-value-max-plus-1", "rejected at last policy check"),
    ("M-truncated-minus-1", "malformed: outer list"),
    ("M-acl-is-string", "malformed: last field"),
    ("U-erc20-transfer", "unsupported: calldata"),
    ("U-legacy-eip155", "unsupported: type byte"),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--sim", choices=list(CONFIGS))
    ap.add_argument("--n", type=int, default=200, help="repetitions per case (max 1000)")
    ap.add_argument("--cases", type=Path, default=REPO_ROOT / "testcases" / "cases.jsonl")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "results")
    ap.add_argument("--note", default="")
    a = ap.parse_args()

    policy, key = load_policy(), load_test_key()
    corpus = {c["id"]: c for c in map(json.loads, a.cases.read_text().splitlines())}
    dev = open_device(a.port, a.sim, policy, key, baud=a.baud)
    info = dev.info()
    problems = check_device_matches_config(info, policy, key)
    if problems:
        sys.exit("device does not match config/:\n  - " + "\n  - ".join(problems))
    if info.get("approval"):
        print("NOTE: BENCH never waits for approval; approval builds bench like policy builds.")
    config = device_config(info)
    ident = build_identity(info)
    print_identity(ident)

    out_dir = a.out / f"{datetime.now():%Y%m%d-%H%M%S}_{info['board']}_{info['env']}_bench"
    out_dir.mkdir(parents=True, exist_ok=True)
    mem_before = dev.mem()
    rows = []
    for cid, desc in BENCH_CASES:
        raw = bytes.fromhex(corpus[cid]["hex"])
        b = dev.bench(a.n, raw)["bench"]
        mhz = b["cpu_mhz"] or 1
        for p in PHASES:
            st = b["cyc"][p]
            rows.append({
                "board": info["board"], "env": info["env"], "config": config,
                "case_id": cid, "description": desc, "len": len(raw), "n": b["n"],
                "status": b["status"], "reason": b["reason"], "phase": p,
                **{f"cyc_{k}": st[k] for k in ("min", "med", "mean", "p95", "max")},
                **{f"us_{k}": round(st[k] / mhz, 2) for k in ("min", "med", "mean", "p95", "max")},
                "wall_us_med": b["us_total"]["med"], "stack_peak": b["stack_peak"],
                "stack_size": b["stack_size"], "heap_free": b["heap_free"], "heap_min_free": b["heap_min_free"],
                "cpu_mhz": b["cpu_mhz"],
            })
        tot = b["cyc"]["total"]
        print(f"  {cid:22s} {b['status']:16s} total med {tot['med'] / mhz / 1000:8.3f} ms   "
              f"stack {b['stack_peak']} B")
    dev.close()

    with (out_dir / "bench.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (out_dir / "env.json").write_text(json.dumps({"device": info, "build": ident, "host": host_env(), "n": a.n,
                                                  "mem_before": mem_before, "note": a.note,
                                                  "simulated": bool(a.sim)}, indent=2))
    print(f"wrote {out_dir / 'bench.csv'}")


if __name__ == "__main__":
    main()

"""Builds every firmware env and records flash / static RAM per build and per library.

    python host/collect_sizes.py [--no-build] [--env esp32_policy ...]

Totals come from the ELF section headers; the per-library breakdown comes from
the linker map (firmware/.pio/build/<env>/firmware.map, enabled in platformio.ini).
Output: results/sizes.json and results/sizes.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from signer_host import REPO_ROOT  # noqa: E402

FW = REPO_ROOT / "firmware"
ENVS = ["esp32_signonly", "esp32_policy", "esp32_approval", "s3_signonly", "s3_policy", "s3_approval"]
FLASH_SECTIONS = {".flash.text", ".flash.rodata", ".iram0.text", ".iram0.vectors", ".dram0.data",
                  ".flash.appdesc", ".rtc.text", ".rtc.data"}
RAM_SECTIONS = {".dram0.data", ".dram0.bss", ".noinit"}
GROUPS = [("signer_core", "libsigner_core.a"), ("trezor_crypto", "libtrezor_crypto.a"),
          ("TFT_eSPI", "libTFT_eSPI.a"), ("arduino_core", "libFrameworkArduino.a"),
          ("app_src", "/src/")]


def pio() -> str:
    exe = REPO_ROOT / ".venv" / "Scripts" / "pio.exe"
    return str(exe) if exe.exists() else "pio"


def group_of(path: str) -> tuple[str, str]:
    p = path.replace("\\", "/")
    m = re.search(r"\(([^)]+)\)$", p)
    obj = m.group(1) if m else p.rsplit("/", 1)[-1]
    for name, key in GROUPS:
        if key in p:
            return name, obj
    return "esp-idf/other", obj


def parse_map(path: Path) -> dict:
    """Sums input-section sizes per (group, object, output section)."""
    sizes: dict = defaultdict(lambda: defaultdict(int))
    objs: dict = defaultdict(lambda: defaultdict(int))
    out_sec = None
    started = False
    pending = None  # input section name on its own line
    line_re = re.compile(r"^\s+(?:(\.\S+)\s+)?0x[0-9a-fA-F]+\s+0x([0-9a-fA-F]+)\s+(\S.*)$")
    for line in path.read_text(errors="replace").splitlines():
        if not started:
            started = line.startswith("Linker script and memory map")
            continue
        if line and not line[0].isspace():
            out_sec = line.split()[0]
            continue
        if out_sec is None or out_sec.startswith((".debug", ".comment", ".xt", ".xtensa")):
            continue
        s = line.strip()
        if s.startswith(".") and len(s.split()) == 1:
            pending = s
            continue
        m = line_re.match(line)
        if not m or ("(" not in m.group(3) and not m.group(3).endswith(".o")):
            pending = None
            continue
        size = int(m.group(2), 16)
        if size == 0:
            continue
        grp, obj = group_of(m.group(3).strip())
        sizes[grp][out_sec] += size
        objs[f"{grp}:{obj}"][out_sec] += size
        pending = None

    def roll(d):
        return {k: {"flash": sum(v for s, v in secs.items() if s in FLASH_SECTIONS),
                    "ram": sum(v for s, v in secs.items() if s in RAM_SECTIONS)} for k, secs in d.items()}

    return {"groups": roll(sizes), "objects": {k: v for k, v in roll(objs).items()
                                               if k.startswith(("signer_core", "trezor_crypto", "app_src"))}}


def elf_totals(env: str, elf: Path) -> dict:
    chip = "esp32s3" if env.startswith("s3") else "esp32"
    tool = Path.home() / ".platformio" / "packages" / f"toolchain-xtensa-{chip}" / "bin" / f"xtensa-{chip}-elf-size.exe"
    out = subprocess.run([str(tool) if tool.exists() else f"xtensa-{chip}-elf-size", "-A", str(elf)],
                         capture_output=True, text=True, check=True).stdout
    secs = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith(".") and parts[1].isdigit():
            secs[parts[0]] = int(parts[1])
    return {"flash": sum(v for k, v in secs.items() if k in FLASH_SECTIONS),
            "static_ram": sum(v for k, v in secs.items() if k in RAM_SECTIONS),
            "sections": secs, "bin_bytes": (elf.parent / "firmware.bin").stat().st_size}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", action="append", help="limit to these envs")
    ap.add_argument("--no-build", action="store_true", help="use existing builds")
    a = ap.parse_args()
    envs = a.env or ENVS

    if not a.no_build:
        cmd = [pio(), "run"] + sum((["-e", e] for e in envs), [])
        print("building:", " ".join(envs))
        subprocess.run(cmd, cwd=FW, check=True, stdout=subprocess.DEVNULL)

    result = {}
    for env in envs:
        bdir = FW / ".pio" / "build" / env
        if not (bdir / "firmware.elf").exists():
            print(f"  {env:16s} not built (run without --no-build)")
            continue
        tot = elf_totals(env, bdir / "firmware.elf")
        mp = bdir / "firmware.map"
        tot["breakdown"] = parse_map(mp) if mp.exists() else None
        result[env] = tot
        print(f"  {env:16s} flash {tot['flash']:8d} B   static RAM {tot['static_ram']:6d} B   bin {tot['bin_bytes']} B")

    out = REPO_ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "sizes.json").write_text(json.dumps(result, indent=2))
    with (out / "sizes.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["env", "group", "flash", "ram"])
        for env, tot in result.items():
            w.writerow([env, "TOTAL", tot["flash"], tot["static_ram"]])
            for g, v in ((tot.get("breakdown") or {}).get("groups") or {}).items():
                w.writerow([env, g, v["flash"], v["ram"]])
    print(f"wrote {out / 'sizes.json'} and sizes.csv")


if __name__ == "__main__":
    main()

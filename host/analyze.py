"""Turns raw results into the tables and figures in docs/results/.

    python host/analyze.py [--include-sim]

Uses the most recent run per (board, env) from results/*/summary.json,
results/*_bench/bench.csv and results/sizes.json. Simulator runs are skipped
unless --include-sim is given (and are then labelled as such).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from signer_host import REPO_ROOT  # noqa: E402

RESULTS = REPO_ROOT / "results"
OUT = REPO_ROOT / "docs" / "results"

# Reference categorical palette, slots 1-2 (validated light-mode pair).
SERIES = ["#257de0", "#f47230"]
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
CATS = ["permitted", "fee_risk", "disallowed", "malformed", "unsupported", "fuzz"]


def latest(paths, key):
    best = {}
    for p in sorted(paths):  # directory names start with a timestamp
        best[key(p)] = p
    return best


def load_runs(include_sim: bool) -> dict:
    runs = {}
    for s in RESULTS.glob("*/summary.json"):
        env = json.loads((s.parent / "env.json").read_text())
        if env.get("simulated") and not include_sim:
            continue
        runs[s.parent] = (json.loads(s.read_text()), env)
    keep = latest(runs, lambda p: (runs[p][0]["board"], runs[p][0]["env"]))
    return {k: runs[p] for k, p in keep.items()}


def load_bench(include_sim: bool) -> list[dict]:
    files = {}
    for f in RESULTS.glob("*_bench/bench.csv"):
        env = json.loads((f.parent / "env.json").read_text())
        if env.get("simulated") and not include_sim:
            continue
        files[f] = env
    keep = latest(files, lambda f: (files[f]["device"]["board"], files[f]["device"]["env"]))
    rows = []
    for f in keep.values():
        rows += list(csv.DictReader(f.open()))
    return rows


def pct(d: dict) -> str:
    return "-" if not d or not d["of"] else f"{d['count']}/{d['of']} ({100 * d['count'] / d['of']:.0f}%)"


def style_axes(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_signed(runs: dict, path: Path) -> bool:
    """Share of requests signed per category: signing-only vs policy, first board with both."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    boards = sorted({b for b, _ in runs})
    for board in boards:
        pair = {s["config"]: s for (b, _), (s, _) in runs.items() if b == board}
        if {"signonly", "policy"} <= pair.keys():
            break
    else:
        return False
    cats = [c for c in CATS if c in pair["policy"]["outcomes_by_category"]]
    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=150)
    h = 0.36
    for i, cfg in enumerate(["signonly", "policy"]):
        vals = []
        for c in cats:
            o = pair[cfg]["outcomes_by_category"].get(c, {})
            tot = sum(o.values())
            vals.append(100 * o.get("SIGNED", 0) / tot if tot else 0)
        ys = [k + (i - 0.5) * (h + 0.04) for k in range(len(cats))]
        ax.barh(ys, vals, height=h, color=SERIES[i], label="signing-only" if i == 0 else "policy checks")
        for y, v in zip(ys, vals):
            ax.text(v + 1, y, f"{v:.0f}%", va="center", fontsize=8, color=TEXT)
    ax.set_yticks(range(len(cats)), cats)
    ax.invert_yaxis()
    ax.set_xlim(0, 110)
    ax.set_xlabel("requests signed (%)", color=TEXT2, fontsize=9)
    ax.set_title(f"Requests signed by category - {board}", loc="left", fontsize=11, color=TEXT, pad=24)
    style_axes(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def fig_overhead(bench: list[dict], path: Path) -> bool:
    """Median parse+policy time per representative request, one series per board."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    pol = [r for r in bench if r["policy_enabled"] == "True"]
    if not pol:
        return False
    boards = sorted({r["board"] for r in pol})[:2]
    cases = list(dict.fromkeys(r["case_id"] for r in pol))
    get = {(r["board"], r["case_id"], r["phase"]): float(r["us_med"]) for r in pol}
    fig, ax = plt.subplots(figsize=(7.2, 3.8), dpi=150)
    h = 0.36 if len(boards) > 1 else 0.6
    for i, b in enumerate(boards):
        vals = [get.get((b, c, "parse"), 0) + get.get((b, c, "policy"), 0) for c in cases]
        off = (i - (len(boards) - 1) / 2) * (h + 0.04)
        ys = [k + off for k in range(len(cases))]
        ax.barh(ys, vals, height=h, color=SERIES[i], label=b)
        for y, v in zip(ys, vals):
            ax.text(v, y, f" {v:.1f}", va="center", fontsize=8, color=TEXT)
    ax.set_yticks(range(len(cases)), cases)
    ax.invert_yaxis()
    ax.set_xlabel("parse + policy, median (µs)", color=TEXT2, fontsize=9)
    title = "Cost of the device checks per request" + (f" - {boards[0]}" if len(boards) == 1 else "")
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=24)
    style_axes(ax)
    if len(boards) > 1:
        ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def main() -> None:
    global RESULTS, OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--include-sim", action="store_true")
    ap.add_argument("--results", type=Path, default=REPO_ROOT / "results", help="raw results directory")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "docs" / "results", help="where README.md and figures go")
    a = ap.parse_args()
    RESULTS, OUT = a.results, a.out
    OUT.mkdir(parents=True, exist_ok=True)

    runs = load_runs(a.include_sim)
    bench = load_bench(a.include_sim)
    sizes_p = RESULTS / "sizes.json"
    sizes = json.loads(sizes_p.read_text()) if sizes_p.exists() else {}
    md = ["# Results", "", "_Generated by `host/analyze.py`. Do not edit by hand; re-run the script._", ""]
    if a.include_sim:
        md += ["> **Includes SIMULATOR runs.** Simulator rows check the host tooling only; they are not "
               "device measurements.", ""]

    # ---- correctness
    md += ["## 1. Authorization outcomes", ""]
    if runs:
        md += ["| board | build | permitted signed + verified | false rejections | disallowed signed | "
               "fee-risk signed | malformed signed | unsupported signed | oracle mismatches | verify failures |",
               "|---|---|---|---|---|---|---|---|---|---|"]
        for (board, env), (s, _) in sorted(runs.items()):
            m = s["metrics"]
            md.append(f"| {board} | {env} | {pct(m['permitted_acceptance'])} | {pct(m['false_rejection'])} | "
                      f"{pct(m['disallowed_signed'])} | {pct(m['fee_risk_signed'])} | {pct(m['malformed_signed'])} | "
                      f"{pct(m['unsupported_signed'])} | {m['oracle_mismatches']} | {m['verification_failures']} |")
        md += ["", "Outcome counts per category (first repetition of each case):", "",
               "| board | build | category | SIGNED | REJECTED_POLICY | MALFORMED | UNSUPPORTED |", "|---|---|---|---|---|---|---|"]
        for (board, env), (s, _) in sorted(runs.items()):
            for c in CATS:
                o = s["outcomes_by_category"].get(c)
                if o:
                    md.append(f"| {board} | {env} | {c} | {o.get('SIGNED', 0)} | {o.get('REJECTED_POLICY', 0)} | "
                              f"{o.get('MALFORMED', 0)} | {o.get('UNSUPPORTED', 0)} |")
        if fig_signed(runs, OUT / "signed_by_category.png"):
            md += ["", "![Requests signed by category](signed_by_category.png)"]
    else:
        md.append("_No runs yet. Flash a board and run `python host/run_eval.py --port COMx`._")
    md.append("")

    # ---- timing
    md += ["## 2. Processing time (on-device, median of BENCH runs)", ""]
    if bench:
        md += ["| board | build | request | outcome | parse µs | policy µs | hash µs | sign ms | total ms | "
               "check share | stack peak B |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        idx = {(r["board"], r["env"], r["case_id"], r["phase"]): r for r in bench}
        for (board, env, cid) in dict.fromkeys((r["board"], r["env"], r["case_id"]) for r in bench):
            g = lambda p: float(idx[(board, env, cid, p)]["us_med"])  # noqa: E731
            r0 = idx[(board, env, cid, "total")]
            tot = g("total")
            share = 100 * (g("parse") + g("policy")) / tot if tot else 0
            md.append(f"| {board} | {env} | {cid} | {r0['reason'] if r0['status'] != 'SIGNED' else 'SIGNED'} | "
                      f"{g('parse'):.1f} | {g('policy'):.1f} | {g('hash'):.1f} | {g('sign') / 1000:.2f} | "
                      f"{tot / 1000:.3f} | {share:.2f}% | {r0['stack_peak']} |")
        md += ["", "_Signing-only builds report their length check as `parse`. Times are cycle counts divided by "
               "the CPU clock; `stack peak` is the high-water mark of the worker task (16 KB)._"]
        if fig_overhead(bench, OUT / "check_overhead.png"):
            md += ["", "![Check overhead](check_overhead.png)"]
    else:
        md.append("_No benchmark yet. Run `python host/bench.py --port COMx` on each build._")
    md.append("")

    # ---- size
    md += ["## 3. Firmware size", ""]
    if sizes:
        md += ["| build | flash B | static RAM B | signer_core flash B | trezor_crypto flash B |", "|---|---|---|---|---|"]
        for env, t in sizes.items():
            g = (t.get("breakdown") or {}).get("groups", {})
            md.append(f"| {env} | {t['flash']} | {t['static_ram']} | {g.get('signer_core', {}).get('flash', '-')} | "
                      f"{g.get('trezor_crypto', {}).get('flash', '-')} |")
        md += ["", "Policy cost (policy build minus signing-only build of the same board):", "",
               "| board | flash delta B | static RAM delta B |", "|---|---|---|"]
        for b in ("esp32", "s3"):
            p, s = sizes.get(f"{b}_policy"), sizes.get(f"{b}_signonly")
            if p and s:
                md.append(f"| {b} | {p['flash'] - s['flash']:+d} | {p['static_ram'] - s['static_ram']:+d} |")
    else:
        md.append("_No size data. Run `python host/collect_sizes.py`._")
    md.append("")

    # ---- provenance
    md += ["## 4. Provenance", ""]
    for (board, env), (s, e) in sorted(runs.items()):
        d, h = e["device"], e["host"]
        md.append(f"- **{board} / {env}**: fw {d.get('fw')}, {d.get('chip', '?')} rev {d.get('chip_rev', '?')}, "
                  f"{d.get('cpu_mhz', '?')} MHz, IDF {d.get('sdk', '?')}, Arduino {d.get('arduino', '?')}, "
                  f"commit `{h.get('git_commit')}`, {s['cases']} cases x {s['repeat']}, run {e['started']}"
                  + (" **(SIMULATED)**" if e.get("simulated") else ""))
    (OUT / "README.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote {OUT / 'README.md'}")


if __name__ == "__main__":
    main()

"""Turns raw results into the tables and figures in docs/results/.

    python host/analyze.py [--include-sim]

Uses the most recent run per (board, configuration) from results/*/summary.json,
results/*_bench/bench.csv and results/sizes.json. Simulator runs are skipped
unless --include-sim is given (and are then labelled as such). Runs made with
firmware 0.1.x (before the model split) are labelled "pilot".
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from signer_host import REPO_ROOT  # noqa: E402
from signer_host.reference import LEGACY_CONFIG  # noqa: E402

RESULTS = REPO_ROOT / "results"
OUT = REPO_ROOT / "docs" / "results"

# Reference categorical palette, slots 1-3 (validated all-pairs in light mode).
# Colour follows the configuration, never its position in a chart.
CONFIG_ORDER = ["raw", "m0", "m1_nofee"]
COLOR = {"m1_nofee": "#257de0", "raw": "#f47230", "m0": "#00b894"}
LABEL = {"raw": "raw control", "m0": "Model 0 (format)", "m1_nofee": "Model 1 (policy, no fee cap)"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
CATS = ["permitted", "fee_risk", "disallowed", "malformed", "unsupported", "fuzz"]


def latest(paths, key):
    best = {}
    for p in sorted(paths):  # directory names start with a timestamp
        best[key(p)] = p
    return best


def cfg_of(name: str) -> str:
    return LEGACY_CONFIG.get(name, name)


def evidence(env: dict) -> str:
    if env.get("simulated"):
        return "SIMULATED"
    fw = str(env.get("device", {}).get("fw", ""))
    return f"pilot (fw {fw})" if fw.startswith("0.1") else "board"


def load_runs(include_sim: bool) -> dict:
    """Latest run per (board, config) -> (summary, env.json)."""
    runs = {}
    for s in RESULTS.glob("*/summary.json"):
        env = json.loads((s.parent / "env.json").read_text())
        if env.get("simulated") and not include_sim:
            continue
        summ = json.loads(s.read_text())
        summ["config"] = cfg_of(summ["config"])
        runs[s.parent] = (summ, env)
    keep = latest(runs, lambda p: (runs[p][0]["board"], runs[p][0]["config"]))
    return {k: runs[p] for k, p in keep.items()}


def load_bench(include_sim: bool) -> list[dict]:
    files = {}
    for f in RESULTS.glob("*_bench/bench.csv"):
        env = json.loads((f.parent / "env.json").read_text())
        if env.get("simulated") and not include_sim:
            continue
        files[f] = env
    def config(f):
        d = files[f]["device"]
        return d.get("config") or cfg_of("policy" if d.get("policy_enabled") else "signonly")

    keep = latest(files, lambda f: (files[f]["device"]["board"], config(f)))
    rows = []
    for f in keep.values():
        for r in csv.DictReader(f.open()):
            r["config"] = config(f)
            r["evidence"] = evidence(files[f])
            rows.append(r)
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
    """Share of requests signed per category for every configuration on one board."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    by_board: dict[str, dict] = {}
    for (b, c), (s, e) in runs.items():
        by_board.setdefault(b, {})[c] = (s, e)
    if not by_board:
        return False
    board = max(by_board, key=lambda b: (len(by_board[b]), b == "esp32-devkit-v1"))
    cfgs = [c for c in CONFIG_ORDER if c in by_board[board]]
    if len(cfgs) < 2:
        return False
    cats = [c for c in CATS if any(c in by_board[board][k][0]["outcomes_by_category"] for k in cfgs)]
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=150)
    h = 0.8 / len(cfgs)
    for i, cfg in enumerate(cfgs):
        s, e = by_board[board][cfg]
        vals = []
        for c in cats:
            o = s["outcomes_by_category"].get(c, {})
            tot = sum(o.values())
            vals.append(100 * o.get("SIGNED", 0) / tot if tot else 0)
        ys = [k + (i - (len(cfgs) - 1) / 2) * h for k in range(len(cats))]
        tag = "" if evidence(e) == "board" else f" - {evidence(e)}"
        ax.barh(ys, vals, height=h - 0.04, color=COLOR[cfg], label=LABEL[cfg] + tag)
        for y, v in zip(ys, vals):
            ax.text(v + 1, y, f"{v:.0f}%", va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(range(len(cats)), cats)
    ax.invert_yaxis()
    ax.set_xlim(0, 110)
    ax.set_xlabel("requests signed (%)", color=TEXT2, fontsize=9)
    ax.set_title(f"Requests signed by category - {board}", loc="left", fontsize=11, color=TEXT, pad=34)
    style_axes(ax)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, borderaxespad=0.2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return True


def fig_overhead(bench: list[dict], path: Path) -> bool:
    """Median parse+policy time per representative request, per configuration that parses."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [r for r in bench if r["config"] in ("m0", "m1_nofee")]
    if not rows:
        return False
    boards = sorted({r["board"] for r in rows}, key=lambda b: b != "esp32-devkit-v1")
    board = boards[0]
    rows = [r for r in rows if r["board"] == board]
    cfgs = [c for c in CONFIG_ORDER if any(r["config"] == c for r in rows)]
    cases = list(dict.fromkeys(r["case_id"] for r in rows))
    get = {(r["config"], r["case_id"], r["phase"]): float(r["us_med"]) for r in rows}
    ev = {r["config"]: r["evidence"] for r in rows}
    fig, ax = plt.subplots(figsize=(7.2, 3.8), dpi=150)
    h = 0.8 / len(cfgs)
    for i, c in enumerate(cfgs):
        vals = [get.get((c, k, "parse"), 0) + get.get((c, k, "policy"), 0) for k in cases]
        ys = [k + (i - (len(cfgs) - 1) / 2) * h for k in range(len(cases))]
        tag = "" if ev[c] == "board" else f" - {ev[c]}"
        ax.barh(ys, vals, height=h - 0.04, color=COLOR[c], label=LABEL[c] + tag)
        for y, v in zip(ys, vals):
            ax.text(v, y, f" {v:.1f}", va="center", fontsize=7.5, color=TEXT)
    ax.set_yticks(range(len(cases)), cases)
    ax.invert_yaxis()
    ax.set_xlabel("parse + policy, median (µs)", color=TEXT2, fontsize=9)
    ax.set_title(f"Cost of the device checks per request - {board}", loc="left", fontsize=11, color=TEXT, pad=24)
    style_axes(ax)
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
        order = lambda kv: (kv[0][0], CONFIG_ORDER.index(kv[0][1]) if kv[0][1] in CONFIG_ORDER else 99)  # noqa: E731
        md += ["Categories are defined against the Model 1 policy, so `disallowed signed` is the share of "
               "policy-violating requests a configuration signs.", "",
               "| board | config | build | evidence | permitted signed + verified | false rejections | disallowed signed | "
               "fee-risk signed | malformed signed | unsupported signed | oracle mismatches | verify failures |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for (board, cfg), (s, e) in sorted(runs.items(), key=order):
            m = s["metrics"]
            md.append(f"| {board} | {cfg} | {s['env']} | {evidence(e)} | {pct(m['permitted_acceptance'])} | "
                      f"{pct(m['false_rejection'])} | "
                      f"{pct(m['disallowed_signed'])} | {pct(m['fee_risk_signed'])} | {pct(m['malformed_signed'])} | "
                      f"{pct(m['unsupported_signed'])} | {m['oracle_mismatches']} | {m['verification_failures']} |")
        md += ["", "Outcome counts per category (first repetition of each case):", "",
               "| board | config | category | SIGNED | REJECTED_POLICY | MALFORMED | UNSUPPORTED |", "|---|---|---|---|---|---|---|"]
        for (board, cfg), (s, _) in sorted(runs.items(), key=order):
            for c in CATS:
                o = s["outcomes_by_category"].get(c)
                if o:
                    md.append(f"| {board} | {cfg} | {c} | {o.get('SIGNED', 0)} | {o.get('REJECTED_POLICY', 0)} | "
                              f"{o.get('MALFORMED', 0)} | {o.get('UNSUPPORTED', 0)} |")
        if fig_signed(runs, OUT / "signed_by_category.png"):
            md += ["", "![Requests signed by category](signed_by_category.png)"]
    else:
        md.append("_No runs yet. Flash a board and run `python host/run_eval.py --port COMx`._")
    md.append("")

    # ---- timing
    md += ["## 2. Processing time (on-device, median of BENCH runs)", ""]
    if bench:
        md += ["| board | config | evidence | request | outcome | parse µs | policy µs | hash µs | sign ms | total ms | "
               "check share | stack peak B |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        idx = {(r["board"], r["config"], r["case_id"], r["phase"]): r for r in bench}
        keys = dict.fromkeys((r["board"], r["config"], r["case_id"]) for r in bench)
        for (board, cfg, cid) in sorted(keys, key=lambda k: (k[0], CONFIG_ORDER.index(k[1]) if k[1] in CONFIG_ORDER else 99)):
            g = lambda p: float(idx[(board, cfg, cid, p)]["us_med"])  # noqa: E731
            r0 = idx[(board, cfg, cid, "total")]
            tot = g("total")
            share = 100 * (g("parse") + g("policy")) / tot if tot else 0
            md.append(f"| {board} | {cfg} | {r0['evidence']} | {cid} | {r0['reason'] if r0['status'] != 'SIGNED' else 'SIGNED'} | "
                      f"{g('parse'):.1f} | {g('policy'):.1f} | {g('hash'):.1f} | {g('sign') / 1000:.2f} | "
                      f"{tot / 1000:.3f} | {share:.2f}% | {r0['stack_peak']} |")
        md += ["", "_The raw control reports its length check as `parse`. Times are cycle counts divided by "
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
        md += ["", "Size differences between configurations of the same board:", "",
               "| board | comparison | flash delta B | static RAM delta B |", "|---|---|---|---|"]
        for b in ("esp32", "s3"):
            for hi, lo, what in (("m0", "raw", "Model 0 parser + scope checks"),
                                 ("m1_nofee", "m0", "Model 1 policy over Model 0"),
                                 ("m1_nofee", "raw", "Model 1 over raw control")):
                p, q = sizes.get(f"{b}_{hi}"), sizes.get(f"{b}_{lo}")
                if p and q:
                    md.append(f"| {b} | {what} (`{hi}` - `{lo}`) | {p['flash'] - q['flash']:+d} | "
                              f"{p['static_ram'] - q['static_ram']:+d} |")
    else:
        md.append("_No size data. Run `python host/collect_sizes.py`._")
    md.append("")

    # ---- provenance
    md += ["## 4. Provenance", ""]
    for (board, cfg), (s, e) in sorted(runs.items()):
        d, h = e["device"], e["host"]
        b = e.get("build") or {}
        ident = (f"firmware git `{d.get('git')}`, ELF SHA-256 `{str(d.get('elf_sha256'))[:16]}`"
                 if d.get("git") else "firmware revision not reported (fw 0.1.x)")
        md.append(f"- **{board} / {cfg}** (`{s['env']}`, {evidence(e)}): fw {d.get('fw')}, {ident}, "
                  f"{d.get('chip', '?')} rev {d.get('chip_rev', '?')}, {d.get('cpu_mhz', '?')} MHz, "
                  f"IDF {d.get('sdk', '?')}, Arduino {d.get('arduino', '?')}, host commit `{h.get('git_commit')}`, "
                  f"{s['cases']} cases x {s['repeat']}, run {e['started']}"
                  + ("" if b.get("local_build_match") is not False else ", **image differs from local build**"))
    (OUT / "README.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"wrote {OUT / 'README.md'}")


if __name__ == "__main__":
    main()

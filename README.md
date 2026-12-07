# Signer-side Authorization for Hardware Cryptocurrency Wallets Using ESP32

BACSE291 Innovative Design Project, VIT Vellore, 2026-27.

An ESP32 receives **unsigned EIP-1559 (type-2) transactions** from a host computer over USB serial,
checks them, and signs only what its configuration allows, using a **public test key**. Three
configurations are compared on the same board ([plan](docs/project/plan.md), [models](docs/00-overview.md#models)):
**Model 0** validates the transaction format, **Model 1** adds a device-stored policy (chain, recipients,
maximum value, fee bound), and **Model 2** adds bounded ERC-20 approvals. A Python harness generates test
requests, verifies every signature independently, and measures what each configuration signs and what it
costs in time, memory and flash.

```
host (Python)                         ESP32 (firmware)
gen_cases.py ──► run_eval.py ──SIGN──► parse ─► scope ─► policy ─► keccak256 ─► ECDSA sign
                     ▲                   │ reject: MALFORMED / UNSUPPORTED / REJECTED_POLICY
                     └──── JSON ◄────────┘ + per-phase timings, stack peak       TFT status screen
verify.py: recover address, low-s, RFC6979 match, eth_account parse
```

> **The key in `config/test_key.json` is public on purpose. Never send real funds to its address.**

## Hardware

| Part | Used as |
|---|---|
| ESP32 DevKit V1 (ESP32-WROOM-32) | board 1 |
| ESP32-S3 Super Mini | board 2 |
| SPI colour TFT (ST7789 / ILI9341 / ST7735) | status screen; approval screen in the stretch build |

Wiring and display set-up: [docs/01-hardware-setup.md](docs/01-hardware-setup.md).

## Quick start (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r host/requirements.txt
.venv\Scripts\python host/gen_policy_header.py      # config/*.json -> firmware headers
cd firmware
..\.venv\Scripts\pio run                            # builds the default envs
..\.venv\Scripts\pio run -e esp32_m0 -t upload      # flash Model 0 to the DevKit (port auto-detected)
cd ..
.venv\Scripts\python host/demo.py --port COM6       # build identity + one permitted, one disallowed request
.venv\Scripts\python host/run_eval.py --port COM6   # run the corpus, verify every signature
.venv\Scripts\python host/bench.py --port COM6      # on-device timing + stack
.venv\Scripts\python host/collect_sizes.py          # flash / RAM of every build
.venv\Scripts\python host/analyze.py                # -> docs/results/README.md + figures
```

No board yet? `python host/run_eval.py --sim m0` (or `raw`, `m1_nofee`) dry-runs the harness against a Python simulator.
Simulator output is not a measurement and is labelled as such.

## Build matrix

| env (DevKit / S3) | configuration | what it is |
|---|---|---|
| `esp32_m0`, `s3_m0` | Model 0 | strict EIP-1559 native-transfer format + scope checks, then sign |
| `esp32_m1_nofee`, `s3_m1_nofee` | Model 1, fee cap off | Model 0 + chain, recipient allowlist, maximum value |
| `esp32_m1`, `esp32_m2` | Model 1 fee cap on, Model 2 | added for Review 2 |
| `esp32_raw`, `s3_raw` | raw control | hashes and signs any non-empty input (supplemental) |
| `esp32_m1_approval`, `s3_m1_approval` | demo | Model 1 + BOOT-button approval on the TFT |
| `esp32_test`, `s3_test` | Model 1 | Unity tests on the board (`pio test -e esp32_test`) |

Every build reports its configuration, source commit and ELF SHA-256 in `INFO`; the host checks them
before each run ([10](docs/10-reproducibility-log.md#build-identity)).

## Repository layout

```
config/            policy.json, test_key.json  (single source of truth)
firmware/          PlatformIO project
  lib/signer_core/   RLP decoder, EIP-1559 parser, policy, pipeline (portable C)
  lib/trezor_crypto/ vendored secp256k1 ECDSA + Keccak (trezor-firmware core/v2.13.1, MIT)
  src/               serial protocol, benchmarking, TFT display, approval
  test/test_core/    on-target Unity tests (vectors generated from the corpus)
host/              Python harness: encoder, reference oracle, verifier, eval, bench, sizes, analysis
testcases/         cases.jsonl - 418 generated test requests with expected outcomes
results/           raw results (one folder per run) + sizes.json
docs/              design, protocol, test plan, measurement method, results
```

## Documentation

| # | Document |
|---|---|
| 00 | [Overview and research questions](docs/00-overview.md) |
| 01 | [Hardware setup and wiring](docs/01-hardware-setup.md) |
| 02 | [Architecture](docs/02-architecture.md) |
| 03 | [Serial protocol](docs/03-protocol.md) |
| 04 | [Transaction format and parser rules](docs/04-transaction-format.md) |
| 05 | [Policy](docs/05-policy.md) |
| 06 | [Threat model and scope](docs/06-threat-model-and-scope.md) |
| 07 | [Test plan](docs/07-test-plan.md) |
| 08 | [Measurement method](docs/08-measurement-method.md) |
| 09 | [Results (generated)](docs/results/README.md) |
| 10 | [Reproducibility log](docs/10-reproducibility-log.md) |
| 11 | [Report / paper outline](docs/11-report-outline.md) |
| — | [Project plan](docs/project/plan.md) and review handouts: [Review 1](docs/project/review-1.md), [Review 2](docs/project/review-2.md), [Review 3](docs/project/review-3.md) |

## Milestones (review gates from the plan)

| Review | Evidence | Status |
|---|---|---|
| Review 1 - design and baseline | research question, scope, Model 0–2 definitions, test plan, verified Model 0 signature on the DevKit | see [Review 1](docs/project/review-1.md) |
| Review 2 - integration | Model 0 vs 1 on shared transfers, fee cap off/on, initial Model 2, preliminary time/RAM/flash | pending |
| Review 3 - final | live demo (simulated club treasury), final tables and figures, paper draft, reproducibility package | pending |

## Suggested work split (4 people)

| Workstream | Owns |
|---|---|
| Firmware and crypto | `firmware/lib`, `firmware/src/main.cpp`, Unity tests |
| Host harness and corpus | `host/`, `testcases/`, oracle rules (docs 04, 05, 07) |
| Hardware and display | wiring, TFT bring-up, approval build, photos (doc 01) |
| Measurement and report | bench/size runs, `analyze.py`, docs 08, 10, 11, final report |

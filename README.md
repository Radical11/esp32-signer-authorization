# Signer-side Authorization for Hardware Cryptocurrency Wallets Using ESP32

BACSE291 Innovative Design Project, VIT Vellore, 2026-27.

An ESP32 receives **unsigned EIP-1559 (type-2) transactions** from a host computer over USB serial. It
parses the bytes itself, checks them against a **policy stored on the device** (allowed chain, allowed
recipients, maximum value), and signs only the requests that pass, using a **public test key**. A Python
harness on the host generates test requests, verifies every signature independently, and measures how much
time, memory and flash the checks cost compared with a signing-only build.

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
..\.venv\Scripts\pio run                            # builds the 4 default envs
..\.venv\Scripts\pio run -e esp32_policy -t upload  # flash the DevKit (COM port auto-detected)
cd ..
.venv\Scripts\python host/run_eval.py --port COM5   # run the corpus, verify every signature
.venv\Scripts\python host/bench.py --port COM5      # on-device timing + stack
.venv\Scripts\python host/collect_sizes.py          # flash / RAM of every build
.venv\Scripts\python host/analyze.py                # -> docs/results/README.md + figures
```

No board yet? `python host/run_eval.py --sim policy` dry-runs the harness against a Python simulator.
Simulator output is not a measurement and is labelled as such.

## Build matrix

| env | board | what it is |
|---|---|---|
| `esp32_signonly`, `s3_signonly` | DevKit / S3 | baseline: hashes and signs any non-empty input |
| `esp32_policy`, `s3_policy` | DevKit / S3 | parser + scope + policy checks before signing |
| `esp32_approval`, `s3_approval` | DevKit / S3 | stretch: policy + BOOT-button approval on the TFT |
| `esp32_test`, `s3_test` | DevKit / S3 | Unity tests on the board (`pio test -e esp32_test`) |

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

## Milestones

| | Milestone | Status |
|---|---|---|
| M0 | Toolchain + crypto library bring-up (all envs build, Unity tests pass on board) | done (DevKit); S3 pending |
| M1 | Signing-only firmware + host verification | done (DevKit); S3 pending |
| M2 | Strict parser + classification + unit tests | done (DevKit); S3 pending |
| M3 | Policy build generated from `config/policy.json` | done |
| M4 | Corpus (418 cases) + oracle + `run_eval.py` | done (simulator-checked) |
| M5 | `BENCH`, size collection, `analyze.py` | done (DevKit data in docs/results); S3 pending |
| M6 | TFT status display | done (ILI9341 2.4" on DevKit) |
| M7 | Approval stretch build | code done, needs board run |
| M8 | Results + report | after M1–M7 runs |

## Suggested work split (4 people)

| Workstream | Owns |
|---|---|
| Firmware and crypto | `firmware/lib`, `firmware/src/main.cpp`, Unity tests |
| Host harness and corpus | `host/`, `testcases/`, oracle rules (docs 04, 05, 07) |
| Hardware and display | wiring, TFT bring-up, approval build, photos (doc 01) |
| Measurement and report | bench/size runs, `analyze.py`, docs 08, 10, 11, final report |

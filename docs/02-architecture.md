# 02 · Architecture

## Data flow

```mermaid
flowchart LR
  subgraph Host["Host (Python)"]
    G[gen_cases.py<br/>corpus + expected outcomes] --> R[run_eval.py]
    R --> V[verify.py<br/>recover · low-s · RFC6979 · eth_account]
    R --> CSV[(results/…/results.csv)]
  end
  subgraph Dev["ESP32 firmware"]
    L[serial line parser] --> W[worker task<br/>16 KB stack]
    W --> P[strict RLP + EIP-1559 parse]
    P --> S[scope check]
    S --> Q[policy check]
    Q --> A{approval?<br/>stretch only}
    A --> H[keccak256]
    H --> K[secp256k1 ECDSA<br/>RFC6979, low-s]
    P -. MALFORMED .-> X[JSON response]
    S -. UNSUPPORTED .-> X
    Q -. REJECTED_POLICY .-> X
    K --> X
    X --> D[TFT status update]
  end
  R -- "SIGN &lt;hex&gt;" --> L
  X -- one JSON line --> R
```

The policy is compiled into the firmware from `config/policy.json`; the host never sends it.

## Firmware modules

| Module | Path | Role | Platform code? |
|---|---|---|---|
| `rlp` | `firmware/lib/signer_core/src/rlp.c` | canonical-only RLP item decoder | no |
| `tx1559` | `.../tx1559.c` | 9-field type-2 parser + scope check, fixed classification order | no |
| `policy` | `.../policy.c` | chain id, allowlist, value cap, optional fee cap | no |
| `u256` | `.../u256.c` | 256-bit compare, multiply, decimal/ETH formatting | no |
| `pipeline` | `.../pipeline.c` | parse → policy → (approve) → hash → sign, phase timing via callbacks | no |
| `sc_rand_esp` | `.../sc_rand_esp.c` | `random_buffer()` for trezor-crypto from `esp_fill_random` | yes |
| `trezor_crypto` | `firmware/lib/trezor_crypto/` | secp256k1, ECDSA, RFC6979, Keccak-256 (vendored, unmodified) | no |
| `main` | `firmware/src/main.cpp` | serial protocol, worker task, BENCH statistics | yes |
| `display` | `firmware/src/display.cpp` | TFT status and approval screens (TFT_eSPI) | yes |
| `approval` | `firmware/src/approval.cpp` | BOOT-button approve / timeout | yes |

`signer_core` has no Arduino dependency, so the same code can be unit-tested on the board (Unity) and,
with a host C compiler, natively.

### Why trezor-crypto

It is the library used in Trezor hardware wallets, it is plain C99, it provides deterministic RFC6979
nonces, low-s normalisation and the recovery id (`yParity`) that Ethereum needs, and it includes
Keccak-256 (not NIST SHA3-256). The vendored subset is pinned to tag `core/v2.13.1`
(`firmware/lib/trezor_crypto/VERSION`). `USE_PRECOMPUTED_CP=1` enables the precomputed base-point table
(faster signing, about 30 KB more flash), equally in every build.

### Worker task

Every `SIGN` and `BENCH` runs in a freshly created FreeRTOS task with a 16 KB stack on the same core as
the Arduino loop. Creating it per request makes `uxTaskGetStackHighWaterMark` measure only that request,
and keeps the Arduino loop stack (8 KB) out of the measurement.

## Build configurations

| Flag | Values | Effect |
|---|---|---|
| `SIGNER_MODEL` | -1 / 0 / 1 | -1 raw control (no parser), 0 Model 0 (parser + scope), 1 Model 1 (+ policy) |
| `FEE_CAP` | 0 / 1 | 1 enforces `max_fee_wei` from `config/policy.json` (Model 1 fee ablation) |
| `APPROVAL_MODE` | 0 / 1 | 1 adds the TFT + BOOT-button confirmation after the policy |
| `HAS_DISPLAY` | 0 / 1 | 0 replaces display calls with stubs |
| `USE_PRECOMPUTED_CP` | 1 | trezor-crypto base-point table |
| `SC_MAX_TX_BYTES` | 1024 | largest accepted request |

All are set in `firmware/platformio.ini`. Because `SIGNER_MODEL` is a compile-time switch, the size
differences between `*_raw`, `*_m0` and `*_m1_nofee` are the true code cost of the parser and the policy.

## Host modules

| Module | Role |
|---|---|
| `signer_host/encoding.py` | RLP + EIP-1559 encoder; raw helpers for non-canonical encodings |
| `signer_host/reference.py` | independent Python classifier = oracle for expected outcomes |
| `signer_host/verify.py` | signature checks that do not trust the device |
| `signer_host/device.py` | serial client + simulator |
| `gen_policy_header.py` | `config/*.json` → `firmware/src/generated/*.h` |
| `gen_cases.py` / `gen_test_vectors.py` | corpus and Unity vectors |
| `run_eval.py` / `bench.py` / `collect_sizes.py` / `analyze.py` | experiment pipeline |

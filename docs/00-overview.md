# 00 · Overview

Project plan and review handouts: [project/plan.md](project/plan.md) ·
[Review 1](project/review-1.md) · [Review 2](project/review-2.md) · [Review 3](project/review-3.md).

## Problem

Keeping a private key on a separate device does not stop that device from signing a harmful request sent
by a compromised host. Commercial hardware wallets address this with on-device parsing, a display, and
human confirmation. This project compares three signing configurations on inexpensive hardware and
reports the results in an empirical analysis paper.

## Research question

> For a narrowly defined set of Ethereum transactions, how do **format validation**, **native-transfer
> authorization**, and **authorization for one contract operation** differ in the requests they will sign,
> the transactions they support, and the processing time, RAM, and firmware storage they require?

| Part | Measured by |
|---|---|
| Requests signed | per configuration: permitted signed and verified, prohibited signed, permitted refused, malformed and unsupported counts ([07](07-test-plan.md)) |
| Transactions supported | which request types each configuration accepts at all; unsupported operations are reported as a scope result |
| Processing time | per-phase on-device cycles, median and p95: parse, policy, hash, sign ([08](08-measurement-method.md)) |
| RAM and storage | worker-task stack peak, static RAM, flash per build and per library |
| What the rules miss | `fee_risk` cases (fee cap off), repeated requests, calldata ([06](06-threat-model-and-scope.md)) |

## Models

All configurations share one codebase, one USB serial protocol, one signing path (trezor-crypto
secp256k1, RFC 6979, low-s) and one host verifier. `SIGNER_MODEL` and `FEE_CAP` are the only build flags
that differ between timed builds ([platformio.ini](../firmware/platformio.ini)).

| Config | Build (DevKit) | Device behaviour | What it establishes | Status |
|---|---|---|---|---|
| **Model 0** - format validation | `esp32_m0` | Strict EIP-1559 native-transfer parser and scope checks, then sign. No chain, recipient, value or fee rules. | Cost and behaviour of a signer that already validates the format | built, verified on the DevKit (Review 1) |
| **Model 1** - native-transfer authorization | `esp32_m1_nofee` (fee cap off), `esp32_m1` (fee cap on) | Model 0 + device-stored chain ID, recipient allowlist, maximum value and (in `m1`) maximum fee exposure `maxFeePerGas × gasLimit` | Effect of policy on the same path, and the separate effect of the fee cap | `m1_nofee` built and piloted; `m1` needs a fee bound in `config/policy.json` (Review 2) |
| **Model 2** - ERC-20 approval authorization | `esp32_m2` | Model 1 + ERC-20 `approve` to one configured test token: chain, fee exposure, designated spender, maximum allowance, zero native value. Other contract calls stay unsupported. | Added support and cost of rules for one contract operation | specified below, built for Review 2 |
| Raw control (supplemental) | `esp32_raw` | Hashes and signs any non-empty input ≤ 1024 bytes, no parsing | What a "key in a box" signs; isolates parser cost | built and piloted |

`esp32_m1_approval` adds the TFT approval screen and BOOT-button confirmation to Model 1. It is a demo
feature, not a timed configuration. The S3 Super Mini mirrors every build (`s3_*`) for replication after
the DevKit results and the paper draft are ready.

Each request ends in one of: `SIGNED`, `REJECTED_POLICY`, `MALFORMED`, `UNSUPPORTED`
(and `REJECTED_USER` in the approval build). Transport errors and signature-verification failures are
recorded separately from these decisions.

### Planned comparisons

| Comparison | Same inputs | Shows |
|---|---|---|
| Model 0 vs Model 1 (`m0` vs `m1`) | all native-transfer cases | which policy-violating transfers each signs; time, stack, flash of the policy |
| Model 1 fee cap off vs on (`m1_nofee` vs `m1`) | all native-transfer cases, esp. `fee_risk` and fee boundaries | independent effect of the fee bound |
| Model 1 vs Model 2 (`m1` vs `m2`) | native-transfer cases (decisions must be identical) + ERC-20 cases | support gained, cost of the approve rules |
| Raw control vs Model 0 (`raw` vs `m0`) | all cases | what format validation alone refuses, and its cost |

Primary comparison: Model 0, Model 1 with the fee cap on, Model 2, all on the ESP32 DevKit V1.

### Model 2 specification (proposed, to confirm at Review 1)

An ERC-20 approval is in scope for Model 2 when the type-2 transaction has an empty access list,
`to` = the configured test token, and calldata of exactly 68 bytes: selector `0x095ea7b3`, then a
32-byte spender word whose top 12 bytes are zero, then a 32-byte amount.

| Check | Outcome if violated |
|---|---|
| calldata not 4 + 32 + 32 bytes, or spender word with non-zero high bytes | `MALFORMED` |
| selector other than `approve` (e.g. `transfer`, `transferFrom`, `increaseAllowance`), or calldata on a native transfer | `UNSUPPORTED` |
| `to` is not the configured token | `REJECTED_POLICY` (token) |
| chain ID differs | `REJECTED_POLICY` (chain) |
| native `value` ≠ 0 | `REJECTED_POLICY` (value) |
| spender is not the designated spender | `REJECTED_POLICY` (spender) |
| amount > maximum allowance (incl. the "unlimited" 2²⁵⁶−1) | `REJECTED_POLICY` (allowance) |
| fee exposure > bound | `REJECTED_POLICY` (fee) |

An amount of 0 (revoking an approval) is permitted. Native transfers keep exactly the Model 1 decisions.

## Scope

- EIP-1559 (type-2) native-value transfers (non-empty `to`, empty calldata, empty access list) and, in
  Model 2 only, ERC-20 `approve` to one test token.
- The policy is fixed in the device build; the host never supplies it.
- Untrusted host; firmware and policy integrity are assumed. Physical key protection, side channels,
  execution guarantees, cumulative spending limits and general smart-contract support are out of scope.
- Test keys only, offline host; a local test chain only if useful for the demo.

## Deliverables

1. Firmware and host tools (`firmware/`, `host/`).
2. The frozen test corpus with expected decisions per configuration (`testcases/`, oracle in
   `host/signer_host/reference.py`).
3. Saved runs and regenerable tables and figures (`results/`, `docs/results/`).
4. Editable analysis paper draft (`docs/analysis-paper.md`, outline in [11](11-report-outline.md)).
5. Runbook for reproducing the demo and measurements ([10](10-reproducibility-log.md)).

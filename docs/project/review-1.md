# CheeseKeeper IDP — Review 1

**Design and baseline checkpoint**  
BACSE291, Innovative Design Project · VIT Vellore  
**Guide:** AGILANDEESWARI L  
**Review date:** [Confirm with guide] · [Project plan](plan.md)

## Goal

Agree on how the ESP32 signer will be evaluated and demonstrate that it can validate a supported native-transfer request and produce a test signature that the host verifies independently. This establishes the starting point for the analysis paper.

## Work completed

Filled from repository and run evidence. Final Review 1 evidence comes from source commit `2c31e7c`
(branch `review-1`), built from a clean tree on 2026-12-07. Anything not yet verified is marked **pending**.

| Item | Gist of work completed | Evidence or pending item |
|---|---|---|
| Research question and scope | The question compares format validation, native-transfer authorization and authorization for one contract operation. It covers what each signs and supports, and what it costs in time, RAM and flash. Scope: EIP-1559 type-2 native transfers, plus ERC-20 `approve` to one test token in Model 2 only. Trust assumptions: the host is untrusted; firmware and policy integrity are assumed; only a public test key is used. | [docs/00-overview.md](../00-overview.md), [docs/06-threat-model-and-scope.md](../06-threat-model-and-scope.md), [docs/04-transaction-format.md](../04-transaction-format.md) |
| Three experimental models | **Model 0** (`esp32_m0`): strict format and scope checks, then sign. **Model 1** (`esp32_m1_nofee` built; `esp32_m1` with the fee cap pending a fee bound): chain, recipients, maximum value and fee exposure. **Model 2** (`esp32_m2`): bounded ERC-20 `approve`; its rules are specified and the build is pending. The raw control (`esp32_raw`) is supplemental. Planned comparisons: m0 vs m1, m1 fee cap off vs on, m1 vs m2, raw vs m0. | [Models and comparisons](../00-overview.md#models). **Pending:** confirm the Model 2 rules with the guide, and choose the fee bound. |
| Model 0 bring-up | Verified on the DevKit from the clean commit. On-board unit tests: 6/6 passed (Keccak, address, known-answer signature, RLP rules, u256, 218 corpus vectors). Demo: 5/5 requests behaved as expected, and the 3 signatures passed all 5 host checks. Full corpus ×5: 2,090/2,090 attempts match the oracle; 620/620 signatures verified; 0 transport errors. As intended, Model 0 signs the 22 policy-violating transfers and refuses all 41 malformed and 14 unsupported requests. The raw control and Model 1 (fee cap off) were re-run from the same commit; both have 0 mismatches and 0 verification failures. | Board: ESP32 DevKit V1, ESP32-D0WDQ6 rev 1, 240 MHz, MAC b4:8a:0a:b3:65:80. Build: `esp32_m0`, fw 0.2.0, git `2c31e7c4bd1f` (clean), ELF SHA-256 `a185117c892c44be…` (matches the local build). Runs: `results/20261207-205324_…_esp32_test_unity`, `20261207-205401_…_esp32_m0_demo`, `20261207-205407_…_esp32_m0`, `20261207-205655_…_esp32_m0_bench`; baselines `20261207-205750_…_esp32_raw`, `20261207-210224_…_esp32_m1_nofee` (+ `_bench`). |
| Test plan | 418 generated cases (seed 291), each with a stable id, provenance, and the expected outcome under `raw`, `m0` and `m1_nofee`: 38 permitted, 3 fee risk, 22 disallowed, 41 malformed, 14 unsupported, 300 fuzz. The oracle is a separate Python implementation, and the host verifier is independent of the device. Planned before the Review 2 freeze: fee-cap boundary cases, ERC-20 approve cases, and a pinned ethereum/tests subset. Each new category is checked by a teammate who did not write it. | [docs/07-test-plan.md](../07-test-plan.md), `testcases/cases.jsonl`. **Pending:** owners per category (see the table below). |

### Preliminary numbers (Review 1 evidence, not the frozen final runs)

BENCH, P-recipient-0, n = 200 per build, DevKit, all builds from commit `2c31e7c`:

| Build | parse | policy | hash | sign (median / p95) | total | stack peak |
|---|---|---|---|---|---|---|
| `esp32_raw` | 4.6 µs (length check) | — | 209 µs | 24.26 / 24.28 ms | 24.48 ms | 1,664 B |
| `esp32_m0` | 60.8 µs | — | 201 µs | 37.91 / 37.92 ms | 38.17 ms | 1,680 B |
| `esp32_m1_nofee` | 48.9 µs | 19.1 µs | 201 µs | 24.58 / 24.59 ms | 24.85 ms | 1,680 B |

Firmware size (ELF sections, `results/sizes.json`): Model 0's parser and scope checks add 1,160 B of
flash over the raw control, and Model 1's policy adds 876 B over Model 0. Static RAM is identical
(25,812 B) in all three builds.

Corpus runs (418 cases × 5): raw signs 2,080 of 2,090 attempts (all but empty / too long); Model 0
signs 620 (the in-scope transfers, policy-violating ones included); Model 1 signs 330 and refuses every
disallowed transfer.

The checks cost microseconds. Signing time changes between builds that share the same signing code:
`esp32_m0` signed P-recipient-0 in 31.81 ms when built from the uncommitted tree, and in 37.91 ms
from the clean commit. The only difference between those two builds is the revision string. This is a
code-layout effect, not a cost of the checks: see
[08 · Observed effects](../08-measurement-method.md#observed-effects-to-account-for). It is raised for a
decision at Review 2. Pilot runs from the uncommitted tree (2026-12-06) are kept in `results/` and
superseded by these.

## What to show

1. Walk through the flow: [docs/02-architecture.md](../02-architecture.md). The host encodes an unsigned
   transaction and sends `SIGN <hex>` over USB. The ESP32 parses it, checks scope, hashes and signs it.
   The host verifies the signature against the exact bytes it sent.
2. Flash Model 0 and show its build identity:
   ```powershell
   cd firmware; ..\.venv\Scripts\pio run -e esp32_m0 -t upload; cd ..
   ```
   The TFT header reads `MODEL 0 FORMAT`.
3. Send a supported native transfer and show the host verification:
   ```powershell
   .venv\Scripts\python host/demo.py --port COM6 P-recipient-0 D-to-attacker M-truncated-minus-1 U-erc20-approve-max
   ```
   Expected result: P-recipient-0 is signed and passes all 5 checks. D-to-attacker is also signed, because
   Model 0 has no policy; that is the motivation for Model 1. The malformed and unsupported requests are
   refused.
4. Fallback if the live run fails: show `results/20261207-205401_esp32-devkit-v1_esp32_m0_demo/demo.txt`
   (same commit and ELF SHA-256 as the build above, recorded on the board).

## Next direction

Add the fee rule to Model 1: choose a fee bound in `config/policy.json` and build `esp32_m1`. Add the
fee-boundary cases and compare Model 0 and Model 1 on the shared cases. Then implement Model 2 and its
ERC-20 approve cases. Decide how to handle the code-layout timing effect (IRAM placement or a reported
spread) before the frozen runs.

| Workstream | Owner | Due (before Review 2) |
|---|---|---|
| Firmware and builds (`esp32_m1`, `esp32_m2`, IRAM decision) | [name] | [date] |
| Corpus and expected outcomes (fee and approve cases, ethereum/tests subset) | [name] | [date] |
| Hardware evaluation and reproducibility (clean-commit reruns, session log) | [name] | [date] |
| Paper and figures (`docs/analysis-paper.md`: introduction, related work, method) | [name] | [date] |

**Guide feedback and actions:** [Decision, action, owner, and due date.]

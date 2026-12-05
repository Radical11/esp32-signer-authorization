# 00 · Overview

## Problem

Keeping a private key on a separate device does not stop that device from signing a harmful request sent
by a compromised host. Commercial hardware wallets address this with on-device parsing, a display, and
human confirmation. This project studies a narrower question on inexpensive hardware:

> **How effectively can predefined checks on an ESP32 restrict host-supplied transactions, and what
> additional processing time and memory do those checks require?**

## Research questions

| RQ | Question | Measured by |
|---|---|---|
| RQ1 | Do the checks stop disallowed requests without rejecting permitted ones? | permitted acceptance, disallowed-request signing rate, false rejection rate ([07](07-test-plan.md)) |
| RQ2 | How much time do the checks add to a signature? | per-phase on-device cycles: parse, policy, hash, sign ([08](08-measurement-method.md)) |
| RQ3 | How much memory and flash do they add? | worker-task stack peak, static RAM, flash per build and per library |
| RQ4 | What does a policy of chain + recipient + value *not* cover? | `fee_risk` cases, calldata cases, replay discussion ([06](06-threat-model-and-scope.md)) |

## What is compared

The same corpus runs against two firmware builds on each board:

- **signing-only** — the device hashes and signs any non-empty input (≤ 1024 bytes). This is the baseline
  a "key in a box" provides.
- **policy** — the device parses the bytes strictly, rejects anything outside scope, applies the stored
  policy, and only then hashes and signs.

Each request ends in one of: `SIGNED`, `REJECTED_POLICY`, `MALFORMED`, `UNSUPPORTED`
(and `REJECTED_USER` in the approval build).

## Scope (from the proposal)

- EIP-1559 (type-2) **native-value transfers** only: non-empty `to`, empty calldata, empty access list.
- The policy is fixed on the device before testing; the host never supplies it.
- Firmware and policy integrity are assumed. Physical key extraction, side channels and smart-contract
  effects are out of scope.
- The display and human approval are outside the core study; the approval build is a separate,
  separately reported stretch configuration.

## Deliverables

1. Firmware prototype for two boards (`firmware/`).
2. A reusable, generated test corpus with an independent oracle (`testcases/`, `host/signer_host/reference.py`).
3. Raw results, tables and figures (`results/`, `docs/results/`).
4. A report of findings and limitations ([outline](11-report-outline.md)).

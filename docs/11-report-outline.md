# 11 · Report / paper outline

The proposal leaves the paper direction open: either **experimental results** or an **analysis of
authorization effectiveness and resource trade-offs**. The outline below fits both. Sections marked ★
draw directly on generated results (`docs/results/README.md`).

## 1. Introduction
- Hardware wallets separate the key from the host but still sign what the host sends.
- Question (from [00](00-overview.md)) and contributions: prototype on two ESP32 variants, a reusable
  corpus + oracle, measured effectiveness and cost.

## 2. Background
- EIP-2718 typed envelopes, EIP-1559 fields, RLP and canonical encoding.
- ECDSA/secp256k1, RFC6979, low-s (EIP-2), recovery id.
- How existing hardware wallets verify transactions (parsing + display + confirmation). Cite
  vendor documentation, and avoid claims that cannot be checked.
- ESP32 / ESP32-S3 capabilities and limits (no secure element).

## 3. Threat model and scope
- Summarise [06](06-threat-model-and-scope.md): compromised host, assumed firmware integrity, exclusions.

## 4. Design
- Pipeline and classification order ([04](04-transaction-format.md)); why strict RLP.
- Policy model ([05](05-policy.md)); why it is device-resident.
- Model 0 vs Model 1 (fee cap off/on) vs Model 2 as the experimental contrast; raw control as a supplement.

## 5. Implementation
- Toolchain, library choice, build matrix ([02](02-architecture.md)).
- Protocol ([03](03-protocol.md)) and measurement hooks.
- Display and approval (stretch).

## 6. Evaluation
- 6.1 Method: corpus ([07](07-test-plan.md)), oracle, verification, metrics, measurement ([08](08-measurement-method.md)).
- 6.2 ★ RQ1 effectiveness: outcome table per board × build; signed-by-category figure.
- 6.3 ★ RQ2 time: per-phase medians, check share of total, figure of check overhead.
- 6.4 ★ RQ3 memory and size: stack peaks, flash/static-RAM deltas, per-library breakdown.
- 6.5 ★ RQ4 gaps: `fee_risk` results (base policy vs fee cap), calldata cases, replay argument.
- 6.6 Approval build (if done): outcomes; do not compare human time with compute time.

## 7. Discussion
- What the cost numbers mean next to the signature itself, and whether checks are "free" on this hardware.
- Stateless policies vs spending limits; ERC-20 decoding as the next step.
- Strict parsing as a security property: same bytes signed as broadcast.

## 8. Limitations
- Scope (native transfers only), two boards, corpus is not a proof, no physical security, test key.

## 9. Conclusion and future work

## Appendices
- A. Reason codes ([04](04-transaction-format.md), [05](05-policy.md)).
- B. Full corpus category list ([07](07-test-plan.md)).
- C. Reproducibility record ([10](10-reproducibility-log.md)), software versions, `env.json` excerpts.

## Figures and tables checklist
- [ ] Architecture diagram (from [02](02-architecture.md))
- [ ] Wiring photo per board ([01](01-hardware-setup.md))
- [ ] Table: outcomes per category for each configuration (DevKit; S3 replication if done)
- [ ] Figure: requests signed by category (`docs/results/signed_by_category.png`)
- [ ] Table: per-phase median and p95 times, both boards
- [ ] Figure: check overhead per request (`docs/results/check_overhead.png`)
- [ ] Table: flash / static RAM / stack peak per build
- [ ] TFT screenshots: status screen and approval screen

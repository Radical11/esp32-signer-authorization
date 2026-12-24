# 06 · Threat model and scope

## Assets

- The signing key (here a public **test** key: the study measures authorization, not key secrecy).
- The integrity of what gets signed: only requests the policy allows should ever be signed.

## Adversary

A **compromised host** that fully controls the USB serial link. It can:

- send arbitrary bytes, any number of times, in any order;
- craft transactions that are well-formed, non-canonical, truncated, oversized, or of other types;
- choose all fee, nonce and gas values;
- observe responses and their timing.

## Trusted (assumed, not evaluated)

- Firmware and policy integrity (proposal §5): nobody re-flashes the board or alters its flash.
- The cryptographic library (trezor-crypto) is correct.
- The test harness's independent checks (eth_keys, eth_account) are correct.

## Out of scope

| Topic | Why |
|---|---|
| Physical key extraction, glitching, side channels | no secure element; ESP32 flash encryption / secure boot are not enabled |
| Effects of smart-contract calls | calldata is unsupported, except ERC-20 `approve` to one test token in Model 2; what the token contract does is not evaluated |
| Human verification | the display and BOOT-button approval are optional demo features, not timed configurations |
| Production key management | the key is public and compiled in |
| Network-level replay protection | nonces are not tracked (see [05](05-policy.md)) |

## What the evaluation can and cannot claim

It **can** show, for the defined scope, rules and corpus, which requests each configuration (Model 0,
Model 1 with and without the fee cap, Model 2) signs, whether any permitted request is refused, and what
each configuration costs in time, memory and flash on the measured ESP32 DevKit.

It **cannot** show resistance to physical attacks, completeness of the corpus (no finite test set
proves a parser correct), or the safety of an allowlisted recipient.

## Known limitations of the prototype

- **RNG.** Without Wi-Fi/BT active, the ESP32 RNG is not a true RNG. Here it only blinds the nonce
  inversion; the nonce itself is deterministic (RFC6979), so signatures do not depend on it.
- **Stateless policy.** Repeated in-policy requests are all signed.
- **Fee exposure** when the fee cap is off (`m1_nofee`, `fee_risk` category).
- **Timing.** Rejection paths are much faster than signing, so a host can tell outcomes apart by timing.
  The host already learns the outcome from the response, so this leaks nothing new in this model.

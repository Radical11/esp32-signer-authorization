# 05 · Policy

## Fields

`config/policy.json` is the single source of truth:

```json
{
  "chain_id": 11155111,
  "allowlist": ["0x73EA…528F", "0xFDb8…f51b", "0xC23A…822a"],
  "max_value_wei": "100000000000000000",
  "max_fee_wei": null
}
```

| Field | Check | Reason when violated |
|---|---|---|
| `chain_id` | `chainId == chain_id` (11155111 = Sepolia testnet) | `CHAIN_ID` (30) |
| `allowlist` | `to` byte-equal to one entry | `RECIPIENT` (31) |
| `max_value_wei` | `value ≤ max_value_wei` (0.1 ETH; the limit itself is allowed) | `VALUE_EXCEEDS_MAX` (32) |
| `max_fee_wei` *(extension)* | `maxFeePerGas × gasLimit ≤ max_fee_wei`; `null` disables it | `FEE_EXCEEDS_MAX` (33) |

Checks run in that order and stop at the first failure. All integer comparisons are exact 256-bit
comparisons (`u256.c`); the fee product is computed without overflow in 512 bits.

The recipient addresses are `keccak256("recipient-A" | "recipient-B" | "recipient-C")[12:]`: well-formed
addresses that nobody controls.

## How the policy reaches the device

```
config/policy.json ──host/gen_policy_header.py──► firmware/src/generated/policy_config.h ──build──► flash
```

1. Edit `config/policy.json`.
2. `python host/gen_policy_header.py`
3. Rebuild and re-flash the Model 1 (and later Model 2) builds. The new `policy.id` shows up in `INFO`.
4. `python host/gen_cases.py` and `python host/gen_test_vectors.py` to regenerate expected outcomes.

The host never sends policy to the device (proposal §5). `INFO` reports the compiled-in policy, and
`run_eval.py` refuses to run if it differs from `config/policy.json`. That check catches a forgotten
re-flash; it is not a security mechanism.

## Base policy vs. the fee-cap extension

The proposal's base policy (chain + recipient + value) is what the main experiment uses
(`max_fee_wei: null`). The `fee_risk` test category shows what it misses: a transfer of an allowed value
to an allowed recipient can still authorise a fee of up to `maxFeePerGas × gasLimit`, for example
`10⁶ gwei × 30,000,000 gas = 30,000 ETH`. Under the base policy these are **signed**.

To measure the extension, set for example `"max_fee_wei": "10000000000000000"` (0.01 ETH), regenerate,
re-flash, and rerun. The `fee_risk` cases then become `REJECTED_POLICY / FEE_EXCEEDS_MAX`. Report both
configurations separately.

## What a stateless policy cannot express

- **Replay / repetition.** The device does not track nonces or cumulative spend, so a compromised host
  can obtain any number of in-policy signatures (for example many 0.1 ETH transfers to an allowed
  recipient). A spend limit per time window would need persistent, tamper-resistant state.
- **Recipient intent.** An allowlisted address is trusted completely; if it is a contract, the transfer
  can trigger its fallback code.
- **Token movements.** ERC-20 transfers and approvals are calldata and therefore `UNSUPPORTED` here; a
  policy for them would need ABI decoding (proposal: "only after the core transfer experiment works").

# 04 · Transaction format and parser rules

## What the device signs

An unsigned EIP-1559 transaction ([EIP-1559](https://eips.ethereum.org/EIPS/eip-1559),
[EIP-2718](https://eips.ethereum.org/EIPS/eip-2718)):

```
0x02 || rlp([chainId, nonce, maxPriorityFeePerGas, maxFeePerGas, gasLimit,
             to, value, data, accessList])
```

The signature is ECDSA/secp256k1 over `keccak256` of exactly those bytes. The device returns
`(yParity, r, s)`; the host appends them as the 10th–12th list items to obtain the signed transaction.

| # | Field | In-scope requirement |
|---|---|---|
| 0 | chainId | integer |
| 1 | nonce | integer |
| 2 | maxPriorityFeePerGas | integer |
| 3 | maxFeePerGas | integer |
| 4 | gasLimit | integer |
| 5 | to | **20-byte** address (empty = contract creation → unsupported) |
| 6 | value | integer (wei) |
| 7 | data | **empty** |
| 8 | accessList | **empty list** |

"Integer" means a byte string of at most 32 bytes with no leading zero byte (zero is the empty string `0x80`).

## Strict RLP

The decoder (`rlp.c`, mirrored by `decode_item` in `reference.py`) accepts only canonical encodings:

| Rule | Reason code |
|---|---|
| A single byte `< 0x80` must be its own encoding, not `0x81 xx` | `NONCANONICAL_SINGLE_BYTE` |
| A long-form length must not start with `0x00` | `NONCANONICAL_LENGTH` |
| A long-form length must be ≥ 56 (shorter lengths use the short form) | `NONCANONICAL_LENGTH` |
| A header or payload must not run past the available bytes | `TRUNCATED` |

Within the long-form checks the order is: header bytes present → leading zero → ≥ 56 → payload present.

Strictness matters because two encodings that decode to the same values can hash to different digests,
and a lenient parser that disagrees with the network's decoder lets an attacker show the device one
transaction and broadcast another.

## Classification order

The first failing rule decides the outcome. The C parser and the Python oracle implement the same order,
and the Unity tests check the C code against the oracle's answers on 218 vectors.

| Step | Check | Outcome / reason |
|---|---|---|
| 1 | length 0 | `MALFORMED / EMPTY` |
| 1 | length > 1024 | `MALFORMED / TOO_LONG` |
| 2 | first byte ≥ `0xc0` (legacy RLP list) | `UNSUPPORTED / TX_TYPE` |
| 2 | first byte `0x80`–`0xbf` (not a valid type) | `MALFORMED / BAD_ENVELOPE` |
| 2 | first byte ≠ `0x02` | `UNSUPPORTED / TX_TYPE` |
| 3 | outer item fails strict RLP | the RLP reason |
| 3 | outer item is a string | `MALFORMED / NOT_A_LIST` |
| 3 | bytes after the outer list | `MALFORMED / TRAILING_BYTES` |
| 4 | an item inside the list fails strict RLP | the RLP reason |
| 5 | not exactly 9 items (a 10th item is detected before decoding it) | `MALFORMED / FIELD_COUNT` |
| 6 | per field, in field order: integer field is a list | `MALFORMED / EXPECTED_STRING` |
| 6 | integer has a leading zero | `MALFORMED / NONCANONICAL_INT` |
| 6 | integer longer than 32 bytes | `MALFORMED / INT_TOO_LARGE` |
| 6 | `to` is a list / `data` is a list | `MALFORMED / EXPECTED_STRING` |
| 6 | `to` is neither 0 nor 20 bytes | `MALFORMED / BAD_ADDRESS_LENGTH` |
| 6 | `accessList` is a string | `MALFORMED / EXPECTED_LIST` |
| 7 | `to` empty | `UNSUPPORTED / CONTRACT_CREATION` |
| 7 | `data` non-empty | `UNSUPPORTED / HAS_DATA` |
| 7 | `accessList` non-empty | `UNSUPPORTED / HAS_ACCESS_LIST` |
| 8 | policy ([05](05-policy.md)) | `REJECTED_POLICY / …` |

Two consequences worth stating in the report:

- **Type before structure.** A type-1 envelope followed by garbage is `UNSUPPORTED`, not `MALFORMED`,
  because the device does not parse types it does not support.
- **Malformed before unsupported.** A request with a 19-byte `to` *and* calldata is `MALFORMED`.

## Signing-only build

In the raw control (`SIGNER_MODEL=-1`) only step 1 runs. Everything else, including legacy transactions, garbage
bytes and already-signed transactions, is hashed and signed. That is the baseline the study compares against.

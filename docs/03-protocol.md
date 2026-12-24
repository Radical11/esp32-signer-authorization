# 03 · Serial protocol

- Transport: USB serial, 115200 baud, 8N1 (the S3's native USB ignores the baud rate).
- Requests: one ASCII line ending in `\n`. Hex may have a `0x` prefix and either case.
- Responses: **exactly one line of JSON** per request. Lines that do not start with `{`
  (boot messages, the `# signer … ready` banner) must be ignored.
- One request at a time: the host waits for the response before sending the next line.
- Maximum line: 2 × 1088 hex characters + command. Requests up to 1088 bytes are accepted on the wire so
  the device itself can classify inputs over the 1024-byte limit as `MALFORMED/TOO_LONG`.

## Commands

### `PING`
```json
{"ok":true}
```

### `INFO`
```json
{"fw":"0.2.0","board":"esp32-devkit-v1","env":"esp32_m1_nofee","config":"m1_nofee","model":1,
 "fee_cap":false,"git":"<12 hex>[-dirty]","elf_sha256":"<64 hex>","chip":"ESP32-D0WDQ6","chip_rev":1,
 "cpu_mhz":240,"sdk":"v4.4.7-…","arduino":"2.0.17","built":"Dec  6 2026 21:47:12",
 "policy_enabled":true,"approval":false,"display":true,"max_tx_bytes":1024,
 "address":"0xB81eDd8aae0dbCAd14678014fA26DA6FA56353fA",
 "policy":{"id":"6fc1bd41c72514e6","chain_id":"11155111","max_value_wei":"100000000000000000",
           "max_fee_wei":null,"allow":["0x73EA…528F","0xFDb8…f51b","0xC23A…822a"]}}
```
`config` names the configuration (`raw`, `m0`, `m1_nofee`, …) whose expected outcomes the host uses.
`policy` is `null` when no policy is applied (`raw`, `m0`). `max_fee_wei` is the configured fee bound
(or `null`); `fee_cap` says whether this build enforces it. The host refuses to run if the configuration,
address or policy differs from `config/` (see [10](10-reproducibility-log.md) for `git` and `elf_sha256`).

### `SIGN <hex>`
Signed:
```json
{"status":"SIGNED","reason":"NONE","code":0,"len":71,"v":1,
 "r":"<64 hex>","s":"<64 hex>","digest":"<64 hex>",
 "us":{"parse":61,"policy":4,"hash":95,"sign":19873,"total":20033},
 "cyc":{"parse":14640,"policy":960,"hash":22800,"sign":4769520,"total":4807920},
 "stack_peak":3720}
```
Not signed:
```json
{"status":"REJECTED_POLICY","reason":"RECIPIENT","code":31,"len":71,"us":{…},"cyc":{…},"stack_peak":1404}
```
(Numbers above are illustrative, not measurements.)

- `v` is the EIP-1559 `yParity` (0/1); `r`, `s` are 32-byte big-endian; `s ≤ n/2`.
- `digest` = keccak256 of the exact bytes received.
- `us`/`cyc` are per phase; `total` excludes the human wait in the approval build.
- `stack_peak` = bytes of the 16 KB worker stack used by this request.

### `BENCH <n> <hex>`
Runs the pipeline `n` times (1–1000) in one fresh task, never waits for approval, and returns statistics
over the `n` runs:
```json
{"bench":{"n":200,"len":71,"status":"SIGNED","reason":"NONE","cpu_mhz":240,
  "cyc":{"parse":{"min":…,"med":…,"mean":…,"p95":…,"max":…},"policy":{…},"hash":{…},"sign":{…},"total":{…}},
  "us_total":{"min":…,"med":…,"mean":…,"p95":…,"max":…},
  "stack_size":16384,"stack_peak":3720,"heap_free":281000,"heap_min_free":276000}}
```

### `MEM`
```json
{"heap_free":…,"heap_min_free":…,"heap_largest":…,"heap_total":…}
```

## Errors (transport level, not transaction outcomes)

| `{"error": …}` | Meaning |
|---|---|
| `BAD_HEX` | odd length, non-hex character, or more than 1088 bytes |
| `LINE_TOO_LONG` | line exceeded the buffer; it was discarded |
| `BAD_ARGS` | `BENCH` count missing or outside 1–1000 |
| `UNKNOWN_COMMAND` | — |
| `TASK_CREATE` / `NO_MEMORY` | the worker task or BENCH buffers could not be allocated |

## Status and reason codes

Defined in `firmware/lib/signer_core/src/sc_types.h` and mirrored in `host/signer_host/codes.py`.
The code range gives the status: 1–19 `MALFORMED`, 20–29 `UNSUPPORTED`, 30–39 `REJECTED_POLICY`,
40–49 `REJECTED_USER`, 50+ `ERROR`. The full list with meanings is in
[04 · Transaction format](04-transaction-format.md) and [05 · Policy](05-policy.md).

## Opening the port without resetting the board

On the DevKit, DTR/RTS drive the auto-reset circuit. `SerialDevice` deasserts both before opening the
port, so connecting does not reset the board (`SerialDevice(port, reset=True)` forces a reset). It then
sends `PING` until `{"ok":true}` arrives.

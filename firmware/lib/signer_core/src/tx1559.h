// Strict parser + scope check for unsigned EIP-1559 (type-2) transactions:
//   0x02 || rlp([chainId, nonce, maxPriorityFeePerGas, maxFeePerGas,
//                gasLimit, to, value, data, accessList])
//
// Classification order (the host oracle mirrors this exactly):
//   1. length:    empty -> EMPTY, > SC_MAX_TX_BYTES -> TOO_LONG
//   2. envelope:  first byte >= 0xc0 (legacy) -> UNSUPPORTED/TX_TYPE
//                 0x80..0xbf -> MALFORMED/BAD_ENVELOPE
//                 any type byte other than 0x02 -> UNSUPPORTED/TX_TYPE
//   3. outer RLP: decode error, not a list, trailing bytes
//   4. items:     decode all items of the payload list in order
//   5. count:     exactly 9 items
//   6. fields:    per-field structure checks, in field order
//   7. scope:     contract creation, calldata, access list (in that order)
#ifndef SC_TX1559_H
#define SC_TX1559_H

#include "sc_types.h"

#ifdef __cplusplus
extern "C" {
#endif

#define SC_TX_FIELDS 9

typedef struct {
  sc_bytes_t chain_id;
  sc_bytes_t nonce;
  sc_bytes_t max_priority_fee;
  sc_bytes_t max_fee;
  sc_bytes_t gas_limit;
  sc_bytes_t to;     // 20 bytes after a successful parse
  sc_bytes_t value;
  sc_bytes_t data;   // empty after a successful parse
  sc_bytes_t access_list;  // payload of the (empty) list
} sc_tx1559_t;

// Returns SC_R_NONE when `raw` is an in-scope type-2 native transfer;
// otherwise the first failing rule's reason (see order above).
sc_reason_t sc_tx1559_parse(const uint8_t *raw, size_t len, sc_tx1559_t *tx);

#ifdef __cplusplus
}
#endif

#endif

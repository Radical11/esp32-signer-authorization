// Strict (canonical-only) RLP item decoder.
// Rules follow the Ethereum Yellow Paper, Appendix B, plus the canonical-form
// requirements geth enforces:
//   - a single byte < 0x80 must be encoded as itself (not 0x81 xx)
//   - long-form lengths must not have leading zero bytes and must be >= 56
//   - a declared length must not run past the available bytes
#ifndef SC_RLP_H
#define SC_RLP_H

#include <stdbool.h>
#include "sc_types.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  const uint8_t *payload;  // first byte of the payload
  size_t len;              // payload length
  bool is_list;
} rlp_item_t;

// Decode one item starting at buf[0], with `avail` bytes available.
// On success returns SC_R_NONE, fills *it and sets *consumed = header + payload.
sc_reason_t rlp_decode(const uint8_t *buf, size_t avail, rlp_item_t *it,
                       size_t *consumed);

#ifdef __cplusplus
}
#endif

#endif

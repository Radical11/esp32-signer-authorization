#include "tx1559.h"

#include <string.h>

#include "rlp.h"

enum { F_CHAIN, F_NONCE, F_TIP, F_MAXFEE, F_GAS, F_TO, F_VALUE, F_DATA, F_ACL };

static sc_reason_t check_int(const rlp_item_t *it) {
  if (it->is_list) return SC_R_EXPECTED_STRING;
  if (it->len > 0 && it->payload[0] == 0) return SC_R_NONCANONICAL_INT;
  if (it->len > 32) return SC_R_INT_TOO_LARGE;
  return SC_R_NONE;
}

sc_reason_t sc_tx1559_parse(const uint8_t *raw, size_t len, sc_tx1559_t *tx) {
  rlp_item_t outer, items[SC_TX_FIELDS];
  size_t used = 0;
  sc_reason_t r;

  // 1. length
  if (len == 0) return SC_R_EMPTY;
  if (len > SC_MAX_TX_BYTES) return SC_R_TOO_LONG;

  // 2. envelope / type byte (EIP-2718)
  if (raw[0] >= 0xc0) return SC_R_TX_TYPE;        // legacy RLP-list tx
  if (raw[0] >= 0x80) return SC_R_BAD_ENVELOPE;   // not a valid type byte
  if (raw[0] != 0x02) return SC_R_TX_TYPE;        // type 0x00/0x01/0x03/...

  // 3. outer list
  r = rlp_decode(raw + 1, len - 1, &outer, &used);
  if (r != SC_R_NONE) return r;
  if (!outer.is_list) return SC_R_NOT_A_LIST;
  if (used != len - 1) return SC_R_TRAILING_BYTES;

  // 4 + 5. decode items, require exactly 9
  const uint8_t *cur = outer.payload;
  size_t left = outer.len, n = 0;
  while (left > 0) {
    if (n == SC_TX_FIELDS) return SC_R_FIELD_COUNT;  // a 10th item exists
    r = rlp_decode(cur, left, &items[n], &used);
    if (r != SC_R_NONE) return r;
    cur += used;
    left -= used;
    n++;
  }
  if (n != SC_TX_FIELDS) return SC_R_FIELD_COUNT;

  // 6. per-field structure, in field order
  for (int f = 0; f < SC_TX_FIELDS; f++) {
    const rlp_item_t *it = &items[f];
    switch (f) {
      case F_TO:
        if (it->is_list) return SC_R_EXPECTED_STRING;
        if (it->len != 0 && it->len != 20) return SC_R_BAD_ADDRESS_LENGTH;
        break;
      case F_DATA:
        if (it->is_list) return SC_R_EXPECTED_STRING;
        break;
      case F_ACL:
        if (!it->is_list) return SC_R_EXPECTED_LIST;
        break;
      default:
        r = check_int(it);
        if (r != SC_R_NONE) return r;
    }
  }

  // 7. scope: plain native-value transfer only
  if (items[F_TO].len == 0) return SC_R_CONTRACT_CREATION;
  if (items[F_DATA].len != 0) return SC_R_HAS_DATA;
  if (items[F_ACL].len != 0) return SC_R_HAS_ACCESS_LIST;

  sc_bytes_t *dst[SC_TX_FIELDS] = {&tx->chain_id, &tx->nonce, &tx->max_priority_fee,
                                   &tx->max_fee,  &tx->gas_limit, &tx->to,
                                   &tx->value,    &tx->data,  &tx->access_list};
  for (int f = 0; f < SC_TX_FIELDS; f++) {
    dst[f]->p = items[f].payload;
    dst[f]->len = items[f].len;
  }
  return SC_R_NONE;
}

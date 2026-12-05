#include "policy.h"

#include <string.h>

#include "u256.h"

sc_reason_t sc_policy_check(const sc_policy_t *pol, const sc_tx1559_t *tx) {
  if (u256_cmp(tx->chain_id.p, tx->chain_id.len, pol->chain_id,
               pol->chain_id_len) != 0)
    return SC_R_CHAIN_ID;

  bool allowed = false;
  for (size_t i = 0; i < pol->allow_count; i++) {
    if (memcmp(tx->to.p, pol->allow[i], 20) == 0) {
      allowed = true;
      break;
    }
  }
  if (!allowed) return SC_R_RECIPIENT;

  if (u256_cmp(tx->value.p, tx->value.len, pol->max_value_wei,
               pol->max_value_len) > 0)
    return SC_R_VALUE_EXCEEDS_MAX;

  if (pol->fee_cap_enabled &&
      !u256_mul_le(tx->max_fee.p, tx->max_fee.len, tx->gas_limit.p,
                   tx->gas_limit.len, pol->max_fee_wei, pol->max_fee_len))
    return SC_R_FEE_EXCEEDS_MAX;

  return SC_R_NONE;
}

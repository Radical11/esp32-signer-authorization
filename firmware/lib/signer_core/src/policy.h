// Device-resident authorization policy.
// The policy is fixed at build time (generated from config/policy.json) and is
// never accepted from the host.
//
// Check order: chain id -> recipient allowlist -> value cap -> fee cap.
#ifndef SC_POLICY_H
#define SC_POLICY_H

#include <stdbool.h>

#include "sc_types.h"
#include "tx1559.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  const uint8_t *chain_id;  // big-endian, any leading zeros ignored
  size_t chain_id_len;
  const uint8_t (*allow)[20];  // permitted recipients
  size_t allow_count;
  const uint8_t *max_value_wei;  // value must be <= this
  size_t max_value_len;
  bool fee_cap_enabled;          // optional extension (off in the base policy)
  const uint8_t *max_fee_wei;    // maxFeePerGas * gasLimit must be <= this
  size_t max_fee_len;
} sc_policy_t;

sc_reason_t sc_policy_check(const sc_policy_t *pol, const sc_tx1559_t *tx);

#ifdef __cplusplus
}
#endif

#endif

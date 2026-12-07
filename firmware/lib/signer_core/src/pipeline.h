// Request pipeline: [parse -> policy -> (approval)] -> keccak256 -> ECDSA sign.
//
// SIGNER_MODEL selects the experimental configuration (docs/00-overview.md):
//   -1  raw control  hashes and signs any non-empty input up to SC_MAX_TX_BYTES
//    0  Model 0      strict EIP-1559 native-transfer format + scope checks, then sign
//    1  Model 1      Model 0 + device policy (chain, recipients, max value, fee cap*)
// * the fee cap is enforced only when the policy has it enabled (build flag FEE_CAP).
#ifndef SC_PIPELINE_H
#define SC_PIPELINE_H

#include <stdbool.h>

#include "policy.h"
#include "sc_types.h"
#include "tx1559.h"

#ifndef SIGNER_MODEL
#define SIGNER_MODEL 1
#endif
#define SC_PARSE_ENABLED (SIGNER_MODEL >= 0)
#define SC_POLICY_ENABLED (SIGNER_MODEL >= 1)

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
  SC_PH_PARSE = 0,
  SC_PH_POLICY,
  SC_PH_HASH,
  SC_PH_SIGN,
  SC_PH_TOTAL,  // wall time of the whole request, excluding human approval
  SC_PH_COUNT
} sc_phase_t;

typedef uint32_t (*sc_clock_fn)(void);
// Returns SC_R_NONE to approve, or SC_R_USER_DECLINED / SC_R_USER_TIMEOUT.
typedef sc_reason_t (*sc_approve_fn)(const sc_tx1559_t *tx, void *ctx);

typedef struct {
  const sc_policy_t *policy;  // used only when SC_POLICY_ENABLED
  const uint8_t *priv_key;    // 32 bytes, TEST KEY ONLY
  sc_clock_fn clock_us;       // optional
  sc_clock_fn clock_cycles;   // optional
  sc_approve_fn approve;      // optional human approval step
  void *approve_ctx;
} sc_config_t;

typedef struct {
  sc_status_t status;
  sc_reason_t reason;
  uint8_t sig[64];  // r || s (low-s)
  uint8_t v;        // yParity, 0 or 1
  uint8_t digest[32];
  bool parsed;      // tx is valid
  sc_tx1559_t tx;
  uint32_t us[SC_PH_COUNT];
  uint32_t cyc[SC_PH_COUNT];
} sc_result_t;

void sc_process(const sc_config_t *cfg, const uint8_t *raw, size_t len,
                sc_result_t *out);

// Ethereum address (20 bytes) of a secp256k1 private key.
bool sc_derive_address(const uint8_t priv[32], uint8_t addr[20]);

#ifdef __cplusplus
}
#endif

#endif

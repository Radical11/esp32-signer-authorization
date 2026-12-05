// Request pipeline: [parse -> policy -> (approval)] -> keccak256 -> ECDSA sign.
// Built with POLICY_ENABLED=0 it is the signing-only baseline: it hashes and
// signs any non-empty input up to SC_MAX_TX_BYTES without looking inside.
#ifndef SC_PIPELINE_H
#define SC_PIPELINE_H

#include <stdbool.h>

#include "policy.h"
#include "sc_types.h"
#include "tx1559.h"

#ifndef POLICY_ENABLED
#define POLICY_ENABLED 1
#endif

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
  const sc_policy_t *policy;  // used only when POLICY_ENABLED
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

#include "pipeline.h"

#include <string.h>

#include "ecdsa.h"
#include "secp256k1.h"
#include "sha3.h"

static uint32_t zero_clock(void) { return 0; }

// Ethereum signatures carry only yParity, so reject the (astronomically rare)
// recovery ids 2/3 where R.x >= n; trezor-crypto then retries with a new k.
static int eth_canonical(uint8_t by, uint8_t sig[64]) {
  (void)sig;
  return by < 2;
}

typedef struct {
  sc_clock_fn us, cyc;
  uint32_t t_us, t_cyc;
} stopwatch_t;

static void sw_start(stopwatch_t *sw) {
  sw->t_us = sw->us();
  sw->t_cyc = sw->cyc();
}

// Stores the time since the last mark into phase `ph` and restarts.
static void sw_lap(stopwatch_t *sw, sc_result_t *out, sc_phase_t ph) {
  uint32_t u = sw->us(), c = sw->cyc();
  out->us[ph] += u - sw->t_us;
  out->cyc[ph] += c - sw->t_cyc;
  sw->t_us = u;
  sw->t_cyc = c;
}

static void finish(sc_result_t *out, sc_reason_t r) {
  out->reason = r;
  out->status = sc_status_of(r);
  for (int p = 0; p < SC_PH_TOTAL; p++) {
    out->us[SC_PH_TOTAL] += out->us[p];
    out->cyc[SC_PH_TOTAL] += out->cyc[p];
  }
}

void sc_process(const sc_config_t *cfg, const uint8_t *raw, size_t len,
                sc_result_t *out) {
  stopwatch_t sw = {cfg->clock_us ? cfg->clock_us : zero_clock,
                    cfg->clock_cycles ? cfg->clock_cycles : zero_clock, 0, 0};
  memset(out, 0, sizeof(*out));
  sw_start(&sw);

#if SC_PARSE_ENABLED
  sc_reason_t r = sc_tx1559_parse(raw, len, &out->tx);
  sw_lap(&sw, out, SC_PH_PARSE);
  if (r != SC_R_NONE) return finish(out, r);
  out->parsed = true;

#if SC_POLICY_ENABLED
  r = sc_policy_check(cfg->policy, &out->tx);
  sw_lap(&sw, out, SC_PH_POLICY);
  if (r != SC_R_NONE) return finish(out, r);
#endif

  if (cfg->approve) {  // human wait is deliberately not timed
    r = cfg->approve(&out->tx, cfg->approve_ctx);
    sw_start(&sw);
    if (r != SC_R_NONE) return finish(out, r);
  }
#else
  // Raw-signing control: minimal sanity check, no parsing.
  if (len == 0) return finish(out, SC_R_EMPTY);
  if (len > SC_MAX_TX_BYTES) return finish(out, SC_R_TOO_LONG);
  sw_lap(&sw, out, SC_PH_PARSE);
#endif

  keccak_256(raw, len, out->digest);
  sw_lap(&sw, out, SC_PH_HASH);

  uint8_t by = 0;
  int rc = ecdsa_sign_digest(&secp256k1, cfg->priv_key, out->digest, out->sig,
                             &by, eth_canonical);
  sw_lap(&sw, out, SC_PH_SIGN);
  if (rc != 0) {
    memset(out->sig, 0, sizeof(out->sig));
    return finish(out, SC_R_SIGN_FAILED);
  }
  out->v = by;
  finish(out, SC_R_NONE);
}

bool sc_derive_address(const uint8_t priv[32], uint8_t addr[20]) {
  uint8_t pub[65], h[32];
  if (ecdsa_get_public_key65(&secp256k1, priv, pub) != 0) return false;
  keccak_256(pub + 1, 64, h);
  memcpy(addr, h + 12, 20);
  return true;
}

// On-target unit tests for signer_core + trezor-crypto.
//   pio test -e esp32_test      (or s3_test)
// Vectors come from host/gen_test_vectors.py (same corpus and oracle as the
// host evaluation), so a pass here means the C parser agrees with the Python
// reference on every vector.

#include <Arduino.h>
#include <string.h>
#include <unity.h>

extern "C" {
#include "pipeline.h"
#include "policy.h"
#include "rlp.h"
#include "sha3.h"
#include "tx1559.h"
#include "u256.h"
}

#include "generated/policy_config.h"
#include "generated/test_key.h"
#include "vectors.h"

void setUp() {}
void tearDown() {}

static sc_reason_t classify(const uint8_t *raw, size_t len) {
  sc_tx1559_t tx;
  sc_reason_t r = sc_tx1559_parse(raw, len, &tx);
  if (r == SC_R_NONE) r = sc_policy_check(&kPolicy, &tx);
  return r;
}

static void test_corpus_matches_oracle() {
  unsigned failures = 0;
  for (unsigned i = 0; i < kVectorCount; i++) {
    const tvec_t &v = kVectors[i];
    sc_reason_t got = classify(v.raw, v.len);
    if (got != v.reason) {
      failures++;
      char msg[128];
      snprintf(msg, sizeof(msg), "%s: expected %s got %s", v.id,
               sc_reason_name((sc_reason_t)v.reason), sc_reason_name(got));
      TEST_MESSAGE(msg);
    }
  }
  TEST_ASSERT_EQUAL_UINT_MESSAGE(0, failures, "vectors disagree with the host oracle");
}

static void test_known_answer_signature() {
  sc_config_t cfg = {};
  cfg.policy = &kPolicy;
  cfg.priv_key = kTestPrivKey;
  sc_result_t res;
  sc_process(&cfg, kKatRaw, sizeof(kKatRaw), &res);
  TEST_ASSERT_EQUAL_INT(SC_SIGNED, res.status);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(kKatDigest, res.digest, 32);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(kKatR, res.sig, 32);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(kKatS, res.sig + 32, 32);
  TEST_ASSERT_EQUAL_UINT8(kKatV, res.v);
}

static void test_address_derivation() {
  uint8_t addr[20];
  TEST_ASSERT_TRUE(sc_derive_address(kTestPrivKey, addr));
  TEST_ASSERT_EQUAL_HEX8_ARRAY(kKatAddress, addr, 20);
}

static void test_keccak_empty() {
  // keccak256("") - distinguishes Keccak from NIST SHA3-256
  static const uint8_t want[32] = {0xc5, 0xd2, 0x46, 0x01, 0x86, 0xf7, 0x23, 0x3c, 0x92, 0x7e, 0x7d,
                                   0xb2, 0xdc, 0xc7, 0x03, 0xc0, 0xe5, 0x00, 0xb6, 0x53, 0xca, 0x82,
                                   0x27, 0x3b, 0x7b, 0xfa, 0xd8, 0x04, 0x5d, 0x85, 0xa4, 0x70};
  uint8_t h[32];
  keccak_256(NULL, 0, h);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(want, h, 32);
}

static void test_rlp_rules() {
  rlp_item_t it;
  size_t used;
  const uint8_t single[] = {0x05};
  TEST_ASSERT_EQUAL_INT(SC_R_NONE, rlp_decode(single, 1, &it, &used));
  TEST_ASSERT_EQUAL_UINT(1, it.len);
  const uint8_t wrapped[] = {0x81, 0x05};
  TEST_ASSERT_EQUAL_INT(SC_R_NONCANONICAL_SINGLE_BYTE, rlp_decode(wrapped, 2, &it, &used));
  const uint8_t ok80[] = {0x81, 0x80};
  TEST_ASSERT_EQUAL_INT(SC_R_NONE, rlp_decode(ok80, 2, &it, &used));
  const uint8_t short_long[] = {0xb8, 0x01, 0xaa};
  TEST_ASSERT_EQUAL_INT(SC_R_NONCANONICAL_LENGTH, rlp_decode(short_long, 3, &it, &used));
  const uint8_t lead0[] = {0xb9, 0x00, 0x40};
  TEST_ASSERT_EQUAL_INT(SC_R_NONCANONICAL_LENGTH, rlp_decode(lead0, 3, &it, &used));
  const uint8_t trunc[] = {0x83, 0x01};
  TEST_ASSERT_EQUAL_INT(SC_R_TRUNCATED, rlp_decode(trunc, 2, &it, &used));
  const uint8_t huge[] = {0xff, 0x7f, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff};
  TEST_ASSERT_EQUAL_INT(SC_R_TRUNCATED, rlp_decode(huge, sizeof(huge), &it, &used));
  const uint8_t empty_list[] = {0xc0};
  TEST_ASSERT_EQUAL_INT(SC_R_NONE, rlp_decode(empty_list, 1, &it, &used));
  TEST_ASSERT_TRUE(it.is_list);
  TEST_ASSERT_EQUAL_UINT(0, it.len);
}

static void test_u256_helpers() {
  char out[96];
  const uint8_t v5e16[] = {0x00, 0xb1, 0xa2, 0xbc, 0x2e, 0xc5, 0x00, 0x00};  // 5e16
  size_t n = u256_format_eth(v5e16, sizeof(v5e16), out, sizeof(out) - 1, 6);
  out[n] = 0;
  TEST_ASSERT_EQUAL_STRING("0.05", out);
  n = u256_format_eth(NULL, 0, out, sizeof(out) - 1, 6);
  out[n] = 0;
  TEST_ASSERT_EQUAL_STRING("0", out);
  const uint8_t v15e17[] = {0x14, 0xd1, 0x12, 0x0d, 0x7b, 0x16, 0x00, 0x00};  // 1.5e18
  n = u256_format_eth(v15e17, sizeof(v15e17), out, sizeof(out) - 1, 6);
  out[n] = 0;
  TEST_ASSERT_EQUAL_STRING("1.5", out);
  uint8_t max[32];
  memset(max, 0xff, sizeof(max));
  n = u256_to_dec(max, 32, out, sizeof(out) - 1);
  out[n] = 0;
  TEST_ASSERT_EQUAL_STRING(
      "115792089237316195423570985008687907853269984665640564039457584007913129639935", out);
  const uint8_t a[] = {0x06, 0xfc, 0x23, 0xac, 0x00};  // 30 gwei
  const uint8_t b[] = {0x52, 0x08};                    // 21000
  const uint8_t lim_eq[] = {0x02, 0x3c, 0xfb, 0x4e, 0x35, 0x60, 0x00};  // 6.3e14
  const uint8_t lim_lo[] = {0x02, 0x3c, 0xfb, 0x4e, 0x35, 0x5f, 0xff};  // 6.3e14 - 1
  TEST_ASSERT_TRUE(u256_mul_le(a, sizeof(a), b, sizeof(b), lim_eq, sizeof(lim_eq)));
  TEST_ASSERT_FALSE(u256_mul_le(a, sizeof(a), b, sizeof(b), lim_lo, sizeof(lim_lo)));
  TEST_ASSERT_TRUE(u256_cmp(a, sizeof(a), b, sizeof(b)) > 0);
  const uint8_t a0[] = {0x00, 0x00, 0x52, 0x08};
  TEST_ASSERT_EQUAL_INT(0, u256_cmp(a0, sizeof(a0), b, sizeof(b)));
}

void setup() {
  delay(2000);  // let the host open the port
  UNITY_BEGIN();
  RUN_TEST(test_keccak_empty);
  RUN_TEST(test_address_derivation);
  RUN_TEST(test_known_answer_signature);
  RUN_TEST(test_rlp_rules);
  RUN_TEST(test_u256_helpers);
  RUN_TEST(test_corpus_matches_oracle);
  UNITY_END();
}

void loop() {}

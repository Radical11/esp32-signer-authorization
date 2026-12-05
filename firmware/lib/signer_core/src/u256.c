#include "u256.h"

#include <string.h>

static void strip(const uint8_t **p, size_t *len) {
  while (*len > 0 && **p == 0) {
    (*p)++;
    (*len)--;
  }
}

int u256_cmp(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen) {
  strip(&a, &alen);
  strip(&b, &blen);
  if (alen != blen) return alen < blen ? -1 : 1;
  return alen ? memcmp(a, b, alen) : 0;
}

bool u256_mul(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen,
              uint8_t out[64]) {
  uint32_t acc[64];
  memset(acc, 0, sizeof(acc));
  if (alen > 32 || blen > 32) return false;
  // Schoolbook multiply into little-endian byte columns (max column sum
  // 32 * 255 * 255 < 2^22, so uint32 cannot overflow).
  for (size_t i = 0; i < alen; i++) {
    uint32_t ai = a[alen - 1 - i];
    for (size_t j = 0; j < blen; j++) acc[i + j] += ai * b[blen - 1 - j];
  }
  uint32_t carry = 0;
  for (size_t k = 0; k < 64; k++) {
    uint32_t v = acc[k] + carry;
    out[63 - k] = (uint8_t)(v & 0xff);
    carry = v >> 8;
  }
  return true;
}

bool u256_mul_le(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen,
                 const uint8_t *limit, size_t limit_len) {
  uint8_t prod[64];
  if (!u256_mul(a, alen, b, blen, prod)) return false;
  return u256_cmp(prod, sizeof(prod), limit, limit_len) <= 0;
}

size_t u256_to_dec(const uint8_t *a, size_t alen, char *out, size_t outsz) {
  uint8_t n[32];
  char tmp[80];
  size_t nd = 0;
  strip(&a, &alen);
  if (alen > 32) return 0;  // callers may pass 64-byte products
  memcpy(n, a, alen);
  if (alen == 0) {
    if (outsz < 1) return 0;
    out[0] = '0';
    return 1;
  }
  size_t len = alen;
  while (len > 0) {  // repeated division by 10
    uint32_t rem = 0;
    for (size_t i = 0; i < len; i++) {
      uint32_t cur = (rem << 8) | n[i];
      n[i] = (uint8_t)(cur / 10);
      rem = cur % 10;
    }
    tmp[nd++] = (char)('0' + rem);
    size_t z = 0;
    while (z < len && n[z] == 0) z++;
    memmove(n, n + z, len - z);
    len -= z;
  }
  if (nd > outsz) return 0;
  for (size_t i = 0; i < nd; i++) out[i] = tmp[nd - 1 - i];
  return nd;
}

size_t u256_format_eth(const uint8_t *wei, size_t len, char *out, size_t outsz,
                       unsigned max_frac) {
  char d[80], p[80];
  size_t nd = u256_to_dec(wei, len, d, sizeof(d));
  size_t pn, w;
  if (nd == 0) return 0;
  // left-pad to at least 19 digits so there is always one integer digit
  if (nd < 19) {
    memset(p, '0', 19 - nd);
    memcpy(p + 19 - nd, d, nd);
    pn = 19;
  } else {
    memcpy(p, d, nd);
    pn = nd;
  }
  w = pn - 18;  // integer digits
  if (w > outsz) return 0;
  memcpy(out, p, w);
  const char *frac = p + w;
  size_t fl = max_frac < 18 ? max_frac : 18;
  while (fl > 0 && frac[fl - 1] == '0') fl--;
  if (fl > 0) {
    if (w + 1 + fl > outsz) return 0;
    out[w++] = '.';
    memcpy(out + w, frac, fl);
    w += fl;
  }
  return w;
}

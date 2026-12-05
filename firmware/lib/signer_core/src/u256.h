// Minimal unsigned big-integer helpers over big-endian byte strings
// (at most 32 bytes each). Leading zero bytes are ignored.
#ifndef SC_U256_H
#define SC_U256_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// <0, 0, >0 like memcmp.
int u256_cmp(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen);

// out = a * b as a 64-byte big-endian number. false if an input is > 32 bytes.
bool u256_mul(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen,
              uint8_t out[64]);

// true when a * b <= limit (exact, no overflow; a, b, limit <= 32 bytes).
bool u256_mul_le(const uint8_t *a, size_t alen, const uint8_t *b, size_t blen,
                 const uint8_t *limit, size_t limit_len);

// Decimal string of a (<= 32 bytes). Returns chars written (no NUL), 0 if
// `out` is too small (needs up to 79 bytes).
size_t u256_to_dec(const uint8_t *a, size_t alen, char *out, size_t outsz);

// Formats a wei amount as ETH with up to `max_frac` fractional digits,
// e.g. "0.1", "12.000345". Returns chars written (no NUL).
size_t u256_format_eth(const uint8_t *wei, size_t len, char *out, size_t outsz,
                       unsigned max_frac);

#ifdef __cplusplus
}
#endif

#endif

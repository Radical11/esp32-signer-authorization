#include "rlp.h"

// Reads a long-form length of `ll` bytes at buf[1..ll].
// Check order (mirrored by host/signer_host/reference.py):
//   header truncated -> leading zero -> value < 56 -> payload truncated
static sc_reason_t read_long(const uint8_t *buf, size_t avail, size_t ll,
                             size_t *len_out) {
  if (1 + ll > avail) return SC_R_TRUNCATED;
  if (buf[1] == 0) return SC_R_NONCANONICAL_LENGTH;
  uint64_t l = 0;
  for (size_t i = 1; i <= ll; i++) l = (l << 8) | buf[i];  // ll <= 8
  if (l < 56) return SC_R_NONCANONICAL_LENGTH;
  if (l > (uint64_t)(avail - 1 - ll)) return SC_R_TRUNCATED;
  *len_out = (size_t)l;
  return SC_R_NONE;
}

sc_reason_t rlp_decode(const uint8_t *buf, size_t avail, rlp_item_t *it,
                       size_t *consumed) {
  if (avail == 0) return SC_R_TRUNCATED;
  const uint8_t b = buf[0];

  if (b < 0x80) {  // single byte, is its own encoding
    it->payload = buf;
    it->len = 1;
    it->is_list = false;
    *consumed = 1;
    return SC_R_NONE;
  }

  if (b <= 0xb7) {  // short string
    size_t l = (size_t)(b - 0x80);
    if (1 + l > avail) return SC_R_TRUNCATED;
    if (l == 1 && buf[1] < 0x80) return SC_R_NONCANONICAL_SINGLE_BYTE;
    it->payload = buf + 1;
    it->len = l;
    it->is_list = false;
    *consumed = 1 + l;
    return SC_R_NONE;
  }

  if (b <= 0xbf) {  // long string
    size_t ll = (size_t)(b - 0xb7), l = 0;
    sc_reason_t r = read_long(buf, avail, ll, &l);
    if (r != SC_R_NONE) return r;
    it->payload = buf + 1 + ll;
    it->len = l;
    it->is_list = false;
    *consumed = 1 + ll + l;
    return SC_R_NONE;
  }

  if (b <= 0xf7) {  // short list
    size_t l = (size_t)(b - 0xc0);
    if (1 + l > avail) return SC_R_TRUNCATED;
    it->payload = buf + 1;
    it->len = l;
    it->is_list = true;
    *consumed = 1 + l;
    return SC_R_NONE;
  }

  {  // long list
    size_t ll = (size_t)(b - 0xf7), l = 0;
    sc_reason_t r = read_long(buf, avail, ll, &l);
    if (r != SC_R_NONE) return r;
    it->payload = buf + 1 + ll;
    it->len = l;
    it->is_list = true;
    *consumed = 1 + ll + l;
    return SC_R_NONE;
  }
}

// Shared result types for the signer core.
// Keep the numeric values and names in sync with host/signer_host/codes.py.
#ifndef SC_TYPES_H
#define SC_TYPES_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Largest unsigned transaction the device accepts (bytes).
#ifndef SC_MAX_TX_BYTES
#define SC_MAX_TX_BYTES 1024
#endif

typedef enum {
  SC_SIGNED = 0,
  SC_REJECTED_POLICY = 1,
  SC_MALFORMED = 2,
  SC_UNSUPPORTED = 3,
  SC_REJECTED_USER = 4,
  SC_ERROR = 5,
} sc_status_t;

typedef enum {
  SC_R_NONE = 0,
  // --- MALFORMED -----------------------------------------------------------
  SC_R_EMPTY = 1,                     // zero-length input
  SC_R_TOO_LONG = 2,                  // input longer than SC_MAX_TX_BYTES
  SC_R_BAD_ENVELOPE = 3,              // first byte in 0x80..0xbf
  SC_R_TRUNCATED = 4,                 // RLP length runs past the end
  SC_R_NONCANONICAL_LENGTH = 5,       // long-form length with leading zero or < 56
  SC_R_NONCANONICAL_SINGLE_BYTE = 6,  // 0x81 followed by a byte < 0x80
  SC_R_NOT_A_LIST = 7,                // type-2 payload is not an RLP list
  SC_R_TRAILING_BYTES = 8,            // bytes after the payload list
  SC_R_FIELD_COUNT = 9,               // payload list does not hold exactly 9 items
  SC_R_EXPECTED_STRING = 10,          // list where a byte string was required
  SC_R_EXPECTED_LIST = 11,            // byte string where accessList was required
  SC_R_NONCANONICAL_INT = 12,         // integer with a leading zero byte
  SC_R_INT_TOO_LARGE = 13,            // integer longer than 32 bytes
  SC_R_BAD_ADDRESS_LENGTH = 14,       // `to` neither 0 nor 20 bytes
  // --- UNSUPPORTED ---------------------------------------------------------
  SC_R_TX_TYPE = 20,           // legacy (RLP list) or typed tx other than 0x02
  SC_R_CONTRACT_CREATION = 21,  // empty `to`
  SC_R_HAS_DATA = 22,           // non-empty calldata
  SC_R_HAS_ACCESS_LIST = 23,    // non-empty access list
  // --- REJECTED_POLICY -----------------------------------------------------
  SC_R_CHAIN_ID = 30,
  SC_R_RECIPIENT = 31,
  SC_R_VALUE_EXCEEDS_MAX = 32,
  SC_R_FEE_EXCEEDS_MAX = 33,
  // --- REJECTED_USER -------------------------------------------------------
  SC_R_USER_DECLINED = 40,
  SC_R_USER_TIMEOUT = 41,
  // --- ERROR ---------------------------------------------------------------
  SC_R_SIGN_FAILED = 50,
} sc_reason_t;

// A view into the caller's buffer (no copy).
typedef struct {
  const uint8_t *p;
  size_t len;
} sc_bytes_t;

const char *sc_status_name(sc_status_t s);
const char *sc_reason_name(sc_reason_t r);
// Status implied by a reason code (SC_R_NONE -> SC_SIGNED).
sc_status_t sc_status_of(sc_reason_t r);

#ifdef __cplusplus
}
#endif

#endif

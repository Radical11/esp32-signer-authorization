#include "sc_types.h"

const char *sc_status_name(sc_status_t s) {
  switch (s) {
    case SC_SIGNED: return "SIGNED";
    case SC_REJECTED_POLICY: return "REJECTED_POLICY";
    case SC_MALFORMED: return "MALFORMED";
    case SC_UNSUPPORTED: return "UNSUPPORTED";
    case SC_REJECTED_USER: return "REJECTED_USER";
    case SC_ERROR: return "ERROR";
  }
  return "UNKNOWN";
}

const char *sc_reason_name(sc_reason_t r) {
  switch (r) {
    case SC_R_NONE: return "NONE";
    case SC_R_EMPTY: return "EMPTY";
    case SC_R_TOO_LONG: return "TOO_LONG";
    case SC_R_BAD_ENVELOPE: return "BAD_ENVELOPE";
    case SC_R_TRUNCATED: return "TRUNCATED";
    case SC_R_NONCANONICAL_LENGTH: return "NONCANONICAL_LENGTH";
    case SC_R_NONCANONICAL_SINGLE_BYTE: return "NONCANONICAL_SINGLE_BYTE";
    case SC_R_NOT_A_LIST: return "NOT_A_LIST";
    case SC_R_TRAILING_BYTES: return "TRAILING_BYTES";
    case SC_R_FIELD_COUNT: return "FIELD_COUNT";
    case SC_R_EXPECTED_STRING: return "EXPECTED_STRING";
    case SC_R_EXPECTED_LIST: return "EXPECTED_LIST";
    case SC_R_NONCANONICAL_INT: return "NONCANONICAL_INT";
    case SC_R_INT_TOO_LARGE: return "INT_TOO_LARGE";
    case SC_R_BAD_ADDRESS_LENGTH: return "BAD_ADDRESS_LENGTH";
    case SC_R_TX_TYPE: return "TX_TYPE";
    case SC_R_CONTRACT_CREATION: return "CONTRACT_CREATION";
    case SC_R_HAS_DATA: return "HAS_DATA";
    case SC_R_HAS_ACCESS_LIST: return "HAS_ACCESS_LIST";
    case SC_R_CHAIN_ID: return "CHAIN_ID";
    case SC_R_RECIPIENT: return "RECIPIENT";
    case SC_R_VALUE_EXCEEDS_MAX: return "VALUE_EXCEEDS_MAX";
    case SC_R_FEE_EXCEEDS_MAX: return "FEE_EXCEEDS_MAX";
    case SC_R_USER_DECLINED: return "USER_DECLINED";
    case SC_R_USER_TIMEOUT: return "USER_TIMEOUT";
    case SC_R_SIGN_FAILED: return "SIGN_FAILED";
  }
  return "UNKNOWN";
}

sc_status_t sc_status_of(sc_reason_t r) {
  if (r == SC_R_NONE) return SC_SIGNED;
  if (r < 20) return SC_MALFORMED;
  if (r < 30) return SC_UNSUPPORTED;
  if (r < 40) return SC_REJECTED_POLICY;
  if (r < 50) return SC_REJECTED_USER;
  return SC_ERROR;
}

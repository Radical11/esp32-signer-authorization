// Status screen + (optional) approval screen on an SPI TFT.
// Every drawing call happens outside the timed region of the pipeline.
#pragma once

#include <stddef.h>
#include <stdint.h>

extern "C" {
#include "pipeline.h"
}

struct DisplayInfo {
  const char *board;
  const char *env;
  const char *label;    // header text, e.g. "MODEL 0 FORMAT"
  const char *address;  // 0x-prefixed checksum address
  int model;            // SIGNER_MODEL: -1 raw control, 0, 1
  bool approval;
  const char *chain_id;   // decimal
  const char *max_value;  // decimal wei
  size_t allow_count;
};

struct Counters {
  uint32_t signed_ = 0, policy = 0, malformed = 0, unsupported = 0, user = 0;
};

void display_init(const DisplayInfo &info);
void display_result(const sc_result_t &res, size_t len, const Counters &c);
void display_bench(uint32_t n, const char *status);
void display_approval(const sc_tx1559_t *tx, uint32_t timeout_ms);
void display_approval_tick(uint32_t remaining_ms, uint32_t timeout_ms);

// EIP-55 checksummed "0x..." (43 bytes incl. NUL).
void eip55(const uint8_t addr[20], char out[43]);

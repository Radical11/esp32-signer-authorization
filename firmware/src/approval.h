// Optional on-device human approval (APPROVAL_MODE=1, stretch goal).
// After the policy passes, the transfer is shown on the TFT and the user has
// APPROVAL_TIMEOUT_MS to press the approve button (BOOT / GPIO0).
#pragma once

extern "C" {
#include "pipeline.h"
}

#ifndef APPROVAL_TIMEOUT_MS
#define APPROVAL_TIMEOUT_MS 30000
#endif

void approval_init();
sc_reason_t approval_prompt(const sc_tx1559_t *tx, void *ctx);

#include "approval.h"

#include <Arduino.h>

#include "display.h"

#ifndef PIN_APPROVE
#define PIN_APPROVE 0
#endif
#ifndef PIN_REJECT
#define PIN_REJECT -1
#endif

static bool pressed(int pin) {
  if (pin < 0 || digitalRead(pin) != LOW) return false;
  delay(30);  // debounce
  if (digitalRead(pin) != LOW) return false;
  while (digitalRead(pin) == LOW) delay(5);  // wait for release
  return true;
}

void approval_init() {
  pinMode(PIN_APPROVE, INPUT_PULLUP);
  if (PIN_REJECT >= 0) pinMode(PIN_REJECT, INPUT_PULLUP);
}

sc_reason_t approval_prompt(const sc_tx1559_t *tx, void *ctx) {
  (void)ctx;
  // Ignore a button that is already held when the prompt appears.
  while (digitalRead(PIN_APPROVE) == LOW) delay(5);
  display_approval(tx, APPROVAL_TIMEOUT_MS);
  const uint32_t start = millis();
  uint32_t last_tick = 0;
  for (;;) {
    uint32_t elapsed = millis() - start;
    if (elapsed >= APPROVAL_TIMEOUT_MS) return SC_R_USER_TIMEOUT;
    if (pressed(PIN_APPROVE)) return SC_R_NONE;
    if (pressed(PIN_REJECT)) return SC_R_USER_DECLINED;
    if (elapsed - last_tick >= 250) {
      display_approval_tick(APPROVAL_TIMEOUT_MS - elapsed, APPROVAL_TIMEOUT_MS);
      last_tick = elapsed;
    }
    delay(10);
  }
}

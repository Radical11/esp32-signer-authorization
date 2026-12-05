// Platform glue for trezor-crypto's random_buffer() on ESP32.
// RFC6979 makes the ECDSA nonce deterministic; randomness here is only used by
// trezor-crypto for side-channel blinding of the nonce inversion.
// Note: the ESP32 RNG is a true RNG only while Wi-Fi/BT or the bootloader
// entropy source is enabled; otherwise it is a PRNG seeded from hardware noise.
#if defined(ESP_PLATFORM)
#include <stddef.h>
#include <stdint.h>

#include "esp_system.h"

void random_buffer(uint8_t *buf, size_t len) { esp_fill_random(buf, len); }
#endif

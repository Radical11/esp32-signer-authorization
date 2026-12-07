#include "display.h"

#include <stdio.h>
#include <string.h>

extern "C" {
#include "sha3.h"
#include "u256.h"
}

void eip55(const uint8_t addr[20], char out[43]) {
  static const char *hex = "0123456789abcdef";
  char lower[40];
  uint8_t h[32];
  for (int i = 0; i < 20; i++) {
    lower[2 * i] = hex[addr[i] >> 4];
    lower[2 * i + 1] = hex[addr[i] & 15];
  }
  keccak_256((const uint8_t *)lower, 40, h);
  out[0] = '0';
  out[1] = 'x';
  for (int i = 0; i < 40; i++) {
    uint8_t nib = (i % 2 == 0) ? (h[i / 2] >> 4) : (h[i / 2] & 15);
    char c = lower[i];
    out[2 + i] = (c >= 'a' && nib >= 8) ? (char)(c - 32) : c;
  }
  out[42] = 0;
}

#if HAS_DISPLAY

#include <Arduino.h>
#include <TFT_eSPI.h>

#ifndef TFT_ROTATION
#define TFT_ROTATION 1  // landscape
#endif

static TFT_eSPI tft;
static DisplayInfo g_info;
static int W, H;        // screen size after rotation
static int F;           // body font (2 = 16 px, 1 = 8 px)
static int LH;          // body line height
static int FBIG;        // big font for the status word
static int y_result;    // top of the result panel

static void short_addr(const char *full, char *out, size_t n) {
  // "0xB81eDd...6353fA"
  snprintf(out, n, "%.8s...%s", full, full + strlen(full) - 6);
}

static void draw_header() {
  uint16_t bg = g_info.model >= 1 ? TFT_NAVY : g_info.model == 0 ? TFT_DARKGREEN : TFT_MAROON;
  tft.fillRect(0, 0, W, LH + 6, bg);
  tft.setTextColor(TFT_WHITE, bg);
  tft.setTextDatum(TL_DATUM);
  tft.drawString(g_info.approval ? "MODEL 1 +APPROVE" : g_info.label, 4, 3, F);
  tft.setTextDatum(TR_DATUM);
  tft.drawString(g_info.board, W - 4, 3, F);
  tft.setTextDatum(TL_DATUM);
}

static void draw_summary() {
  char buf[64], sa[24], eth[32];
  int y = LH + 10;
  tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
  short_addr(g_info.address, sa, sizeof(sa));
  snprintf(buf, sizeof(buf), "Key  %s", sa);
  tft.drawString(buf, 4, y, F);
  y += LH;
  if (g_info.model >= 1) {
    uint8_t wei[32];
    size_t wl = 0;
    // decimal string -> big-endian bytes (small helper: base-10 accumulate)
    memset(wei, 0, sizeof(wei));
    for (const char *p = g_info.max_value; *p; p++) {
      uint32_t carry = (uint32_t)(*p - '0');
      for (int i = 31; i >= 0; i--) {
        uint32_t v = wei[i] * 10u + carry;
        wei[i] = (uint8_t)v;
        carry = v >> 8;
      }
    }
    wl = u256_format_eth(wei, sizeof(wei), eth, sizeof(eth) - 1, 6);
    eth[wl] = 0;
    snprintf(buf, sizeof(buf), "Chain %s", g_info.chain_id);
    tft.drawString(buf, 4, y, F);
    y += LH;
    snprintf(buf, sizeof(buf), "Max %s ETH  Allow %u", eth, (unsigned)g_info.allow_count);
    tft.drawString(buf, 4, y, F);
  } else if (g_info.model == 0) {
    tft.setTextColor(TFT_ORANGE, TFT_BLACK);
    tft.drawString("Format checks only, no policy", 4, y, F);
  } else {
    tft.setTextColor(TFT_ORANGE, TFT_BLACK);
    tft.drawString("No checks: signs any bytes", 4, y, F);
  }
  y += LH + 4;
  tft.drawFastHLine(0, y, W, TFT_DARKGREY);
  y_result = y + 4;
}

static void draw_base() {
  tft.fillScreen(TFT_BLACK);
  draw_header();
  draw_summary();
}

void display_init(const DisplayInfo &info) {
  g_info = info;
#ifdef TFT_BL
  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, TFT_BACKLIGHT_ON);
#endif
  tft.init();
  tft.setRotation(TFT_ROTATION);
  W = tft.width();
  H = tft.height();
  F = (W >= 200) ? 2 : 1;
  LH = (F == 2) ? 17 : 10;
  FBIG = (W >= 200) ? 4 : 2;
  draw_base();
  tft.setTextColor(TFT_DARKGREY, TFT_BLACK);
  tft.drawString("Waiting for host...", 4, y_result, F);
}

static uint16_t status_color(sc_status_t s) {
  switch (s) {
    case SC_SIGNED: return TFT_GREEN;
    case SC_REJECTED_POLICY: return TFT_RED;
    case SC_MALFORMED: return TFT_ORANGE;
    case SC_UNSUPPORTED: return TFT_LIGHTGREY;
    case SC_REJECTED_USER: return TFT_YELLOW;
    default: return TFT_MAGENTA;
  }
}

static bool g_base_dirty = false;  // approval screen replaced the status layout

void display_result(const sc_result_t &res, size_t len, const Counters &c) {
  char buf[64];
  if (g_base_dirty) {
    draw_base();
    g_base_dirty = false;
  }
  tft.fillRect(0, y_result, W, H - y_result, TFT_BLACK);
  int y = y_result;
  uint16_t col = status_color(res.status);
  tft.setTextColor(col, TFT_BLACK);
  tft.drawString(sc_status_name(res.status), 4, y, FBIG);
  y += (FBIG == 4) ? 28 : LH + 2;
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  if (res.status != SC_SIGNED) {
    snprintf(buf, sizeof(buf), "Reason %s", sc_reason_name(res.reason));
    tft.drawString(buf, 4, y, F);
    y += LH;
  }
  snprintf(buf, sizeof(buf), "%u B  total %.2f ms", (unsigned)len,
           res.us[SC_PH_TOTAL] / 1000.0);
  tft.drawString(buf, 4, y, F);
  y += LH;
  if (res.parsed) {
    char to[43], eth[32];
    eip55(res.tx.to.p, to);
    size_t n = u256_format_eth(res.tx.value.p, res.tx.value.len, eth, sizeof(eth) - 1, 6);
    eth[n] = 0;
    snprintf(buf, sizeof(buf), "%.10s... %s ETH", to, eth);
    tft.setTextColor(TFT_LIGHTGREY, TFT_BLACK);
    tft.drawString(buf, 4, y, F);
  }
  snprintf(buf, sizeof(buf), "OK %lu POL %lu MAL %lu UNS %lu USR %lu",
           (unsigned long)c.signed_, (unsigned long)c.policy, (unsigned long)c.malformed,
           (unsigned long)c.unsupported, (unsigned long)c.user);
  tft.setTextColor(TFT_DARKGREY, TFT_BLACK);
  tft.drawString(buf, 4, H - LH - 2, F);
}

void display_bench(uint32_t n, const char *status) {
  char buf[48];
  tft.fillRect(0, y_result, W, H - y_result, TFT_BLACK);
  tft.setTextColor(TFT_CYAN, TFT_BLACK);
  tft.drawString("BENCHMARK", 4, y_result, FBIG);
  snprintf(buf, sizeof(buf), "%lu runs, last %s", (unsigned long)n, status);
  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  tft.drawString(buf, 4, y_result + ((FBIG == 4) ? 28 : LH + 2), F);
}

void display_approval(const sc_tx1559_t *tx, uint32_t timeout_ms) {
  char buf[64], to[43], eth[40];
  uint8_t fee[64];
  g_base_dirty = true;
  tft.fillScreen(TFT_BLACK);
  tft.fillRect(0, 0, W, LH + 6, TFT_OLIVE);
  tft.setTextColor(TFT_WHITE, TFT_OLIVE);
  tft.drawString("APPROVE TRANSFER?", 4, 3, F);
  int y = LH + 10;
  tft.setTextColor(TFT_WHITE, TFT_BLACK);

  char chain[80];
  size_t n = u256_to_dec(tx->chain_id.p, tx->chain_id.len, chain, sizeof(chain) - 1);
  chain[n] = 0;
  snprintf(buf, sizeof(buf), "Chain %s", chain);
  tft.drawString(buf, 4, y, F);
  y += LH;

  eip55(tx->to.p, to);
  tft.drawString("To", 4, y, F);
  y += LH;
  tft.setTextColor(TFT_YELLOW, TFT_BLACK);
  snprintf(buf, sizeof(buf), "%.22s", to);       // first half
  tft.drawString(buf, 4, y, F);
  y += LH;
  tft.drawString(to + 22, 4, y, F);               // second half
  y += LH;

  tft.setTextColor(TFT_WHITE, TFT_BLACK);
  n = u256_format_eth(tx->value.p, tx->value.len, eth, sizeof(eth) - 1, 9);
  eth[n] = 0;
  snprintf(buf, sizeof(buf), "Value %s ETH", eth);
  tft.drawString(buf, 4, y, F);
  y += LH;

  if (u256_mul(tx->max_fee.p, tx->max_fee.len, tx->gas_limit.p, tx->gas_limit.len, fee) &&
      (n = u256_format_eth(fee, sizeof(fee), eth, sizeof(eth) - 1, 9)) > 0) {
    eth[n] = 0;
  } else {
    strcpy(eth, ">2^256");
  }
  snprintf(buf, sizeof(buf), "Max fee %s ETH", eth);
  tft.drawString(buf, 4, y, F);

  tft.setTextColor(TFT_GREEN, TFT_BLACK);
  tft.drawString("BOOT = sign   wait = reject", 4, H - 2 * LH - 6, F);
  display_approval_tick(timeout_ms, timeout_ms);
}

void display_approval_tick(uint32_t remaining_ms, uint32_t timeout_ms) {
  int bar = (int)((uint64_t)(W - 8) * remaining_ms / (timeout_ms ? timeout_ms : 1));
  int y = H - 8;
  tft.fillRect(4, y, bar, 5, TFT_GREEN);
  tft.fillRect(4 + bar, y, W - 8 - bar, 5, TFT_DARKGREY);
}

#else  // no display: stubs

void display_init(const DisplayInfo &) {}
void display_result(const sc_result_t &, size_t, const Counters &) {}
void display_bench(uint32_t, const char *) {}
void display_approval(const sc_tx1559_t *, uint32_t) {}
void display_approval_tick(uint32_t, uint32_t) {}

#endif

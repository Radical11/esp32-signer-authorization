// ESP32 signer-side authorization - device firmware.
//
// Line protocol over USB serial (115200 8N1, '\n' terminated, see docs/03-protocol.md):
//   PING                 -> {"ok":true}
//   INFO                 -> build identity (model, env, git revision, ELF SHA-256), board, address, policy
//   SIGN <hex>           -> decision, signature, per-phase timings
//   BENCH <n> <hex>      -> n repetitions in a fresh task: timing stats + peak stack
//   MEM                  -> heap statistics
// Every response is exactly one line of JSON. Other lines (boot logs) start with
// anything but '{' and are ignored by the host.

#include <Arduino.h>
#include <esp_arduino_version.h>
#include <esp_heap_caps.h>
#include <esp_ota_ops.h>
#include <esp_timer.h>
#include <stdlib.h>

extern "C" {
#include "pipeline.h"
#include "sc_types.h"
}

#include "approval.h"
#include "display.h"
#include "generated/policy_config.h"
#include "generated/test_key.h"

#ifndef FW_VERSION
#define FW_VERSION "0.0.0"
#endif
#ifndef BOARD_NAME
#define BOARD_NAME "unknown"
#endif
#ifndef BUILD_ENV
#define BUILD_ENV "unknown"
#endif
#ifndef APPROVAL_MODE
#define APPROVAL_MODE 0
#endif
#if __has_include("build_id.h")
#include "build_id.h"  // written into the build directory by scripts/build_id.py
#endif
#ifndef FW_GIT_REV
#define FW_GIT_REV "unknown"
#define FW_GIT_DIRTY 1
#endif

// Experimental configuration name, as used in testcases/cases.jsonl "expected".
#if SIGNER_MODEL < 0
#define CONFIG_NAME "raw"
#define CONFIG_LABEL "RAW CONTROL"
#elif SIGNER_MODEL == 0
#define CONFIG_NAME "m0"
#define CONFIG_LABEL "MODEL 0 FORMAT"
#elif SIGNER_MODEL == 1 && FEE_CAP
#define CONFIG_NAME "m1"
#define CONFIG_LABEL "MODEL 1 POLICY+FEE"
#elif SIGNER_MODEL == 1
#define CONFIG_NAME "m1_nofee"
#define CONFIG_LABEL "MODEL 1 POLICY"
#else
#error "unsupported SIGNER_MODEL"
#endif
#ifndef HAS_DISPLAY
#define HAS_DISPLAY 0
#endif

static const uint32_t kBaud = 115200;
static const size_t kRawMax = SC_MAX_TX_BYTES + 64;  // room to test TOO_LONG
static const size_t kLineMax = 2 * kRawMax + 32;
static const uint32_t kBenchMaxN = 1000;
static const uint32_t kWorkerStack = 16384;  // bytes (ESP-IDF StackType_t = 1 byte)

static char g_line[kLineMax + 1];
static size_t g_line_len = 0;
static bool g_line_overflow = false;
static uint8_t g_raw[kRawMax];
static char g_addr[43];
static char g_elf_sha[65];
static Counters g_counters;

static uint32_t clk_us() { return (uint32_t)esp_timer_get_time(); }
static uint32_t clk_cycles() { return ESP.getCycleCount(); }

// ---------------------------------------------------------------- output ----
static void out_hex(const uint8_t *b, size_t n) {
  static const char *hx = "0123456789abcdef";
  char buf[2 * 64 + 1];
  while (n > 0) {
    size_t k = n > 64 ? 64 : n;
    for (size_t i = 0; i < k; i++) {
      buf[2 * i] = hx[b[i] >> 4];
      buf[2 * i + 1] = hx[b[i] & 15];
    }
    buf[2 * k] = 0;
    Serial.print(buf);
    b += k;
    n -= k;
  }
}

static void out_error(const char *code) {
  Serial.printf("{\"error\":\"%s\"}\n", code);
}

static const char *kPhaseNames[SC_PH_COUNT] = {"parse", "policy", "hash", "sign", "total"};

// ----------------------------------------------------------------- input ----
static int hexval(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// Parses an optional "0x"-prefixed hex string. Returns byte count or -1.
static long parse_hex(const char *s, uint8_t *out, size_t cap) {
  if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) s += 2;
  size_t n = strlen(s);
  if (n % 2 != 0 || n / 2 > cap) return -1;
  for (size_t i = 0; i < n / 2; i++) {
    int hi = hexval(s[2 * i]), lo = hexval(s[2 * i + 1]);
    if (hi < 0 || lo < 0) return -1;
    out[i] = (uint8_t)((hi << 4) | lo);
  }
  return (long)(n / 2);
}

// ---------------------------------------------------------------- worker ----
// Each SIGN/BENCH runs in a freshly created task so its stack high-water mark
// reflects only this request.
struct Job {
  const uint8_t *raw;
  size_t len;
  uint32_t n;
  bool approval;
  sc_result_t res;
  uint32_t *cyc[SC_PH_COUNT];  // per-iteration cycles (BENCH only)
  uint32_t *us_total;          // per-iteration wall time (BENCH only)
  uint32_t stack_free_min;
  TaskHandle_t waiter;
};

static void worker(void *arg) {
  Job *j = (Job *)arg;
  sc_config_t cfg = {};
#if SC_POLICY_ENABLED
  cfg.policy = &kPolicy;
#endif
  cfg.priv_key = kTestPrivKey;
  cfg.clock_us = clk_us;
  cfg.clock_cycles = clk_cycles;
#if APPROVAL_MODE
  if (j->approval) cfg.approve = approval_prompt;
#endif
  for (uint32_t i = 0; i < j->n; i++) {
    sc_process(&cfg, j->raw, j->len, &j->res);
    if (j->cyc[0]) {
      for (int p = 0; p < SC_PH_COUNT; p++) j->cyc[p][i] = j->res.cyc[p];
      j->us_total[i] = j->res.us[SC_PH_TOTAL];
    }
  }
  j->stack_free_min = uxTaskGetStackHighWaterMark(NULL);
  xTaskNotifyGive(j->waiter);
  vTaskDelete(NULL);
}

static bool run_job(Job *j) {
  j->waiter = xTaskGetCurrentTaskHandle();
  if (xTaskCreatePinnedToCore(worker, "signer", kWorkerStack, j, uxTaskPriorityGet(NULL),
                              NULL, xPortGetCoreID()) != pdPASS)
    return false;
  ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
  return true;
}

static void count(sc_status_t s) {
  switch (s) {
    case SC_SIGNED: g_counters.signed_++; break;
    case SC_REJECTED_POLICY: g_counters.policy++; break;
    case SC_MALFORMED: g_counters.malformed++; break;
    case SC_UNSUPPORTED: g_counters.unsupported++; break;
    case SC_REJECTED_USER: g_counters.user++; break;
    default: break;
  }
}

// -------------------------------------------------------------- commands ----
static void cmd_info() {
  Serial.printf("{\"fw\":\"%s\",\"board\":\"%s\",\"env\":\"%s\",\"config\":\"%s\",\"model\":%d,"
                "\"fee_cap\":%s,\"git\":\"%s%s\",\"elf_sha256\":\"%s\",\"chip\":\"%s\",\"chip_rev\":%d,"
                "\"cpu_mhz\":%lu,\"sdk\":\"%s\",\"arduino\":\"%d.%d.%d\",\"built\":\"%s %s\","
                "\"policy_enabled\":%s,\"approval\":%s,\"display\":%s,\"max_tx_bytes\":%d,"
                "\"address\":\"%s\",\"policy\":",
                FW_VERSION, BOARD_NAME, BUILD_ENV, CONFIG_NAME, (int)SIGNER_MODEL,
                (SC_POLICY_ENABLED && kPolicy.fee_cap_enabled) ? "true" : "false", FW_GIT_REV,
                FW_GIT_DIRTY ? "-dirty" : "", g_elf_sha, ESP.getChipModel(), ESP.getChipRevision(),
                (unsigned long)getCpuFrequencyMhz(), ESP.getSdkVersion(), ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH, __DATE__, __TIME__,
                SC_POLICY_ENABLED ? "true" : "false", APPROVAL_MODE ? "true" : "false",
                HAS_DISPLAY ? "true" : "false", SC_MAX_TX_BYTES, g_addr);
#if SC_POLICY_ENABLED
  Serial.printf("{\"id\":\"%s\",\"chain_id\":\"%s\",\"max_value_wei\":\"%s\",\"max_fee_wei\":%s%s%s,"
                "\"allow\":[",
                POLICY_ID, POLICY_CHAIN_ID_DEC, POLICY_MAX_VALUE_DEC, POLICY_HAS_MAX_FEE ? "\"" : "",
                POLICY_HAS_MAX_FEE ? POLICY_MAX_FEE_DEC : "null", POLICY_HAS_MAX_FEE ? "\"" : "");
  for (size_t i = 0; i < kPolicy.allow_count; i++) {
    char a[43];
    eip55(kPolicy.allow[i], a);
    Serial.printf("%s\"%s\"", i ? "," : "", a);
  }
  Serial.print("]}");
#else
  Serial.print("null");  // no policy is applied in this configuration
#endif
  Serial.print("}\n");
}

static void cmd_mem() {
  Serial.printf("{\"heap_free\":%u,\"heap_min_free\":%u,\"heap_largest\":%u,\"heap_total\":%u}\n",
                (unsigned)heap_caps_get_free_size(MALLOC_CAP_8BIT),
                (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_8BIT),
                (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_8BIT),
                (unsigned)heap_caps_get_total_size(MALLOC_CAP_8BIT));
}

static void cmd_sign(const char *arg) {
  long n = parse_hex(arg, g_raw, kRawMax);
  if (n < 0) return out_error("BAD_HEX");
  static Job j;
  memset(&j, 0, sizeof(j));
  j.raw = g_raw;
  j.len = (size_t)n;
  j.n = 1;
  j.approval = APPROVAL_MODE;
  if (!run_job(&j)) return out_error("TASK_CREATE");
  const sc_result_t &r = j.res;

  Serial.printf("{\"status\":\"%s\",\"reason\":\"%s\",\"code\":%d,\"len\":%u,",
                sc_status_name(r.status), sc_reason_name(r.reason), (int)r.reason, (unsigned)n);
  if (r.status == SC_SIGNED) {
    Serial.printf("\"v\":%u,\"r\":\"", r.v);
    out_hex(r.sig, 32);
    Serial.print("\",\"s\":\"");
    out_hex(r.sig + 32, 32);
    Serial.print("\",\"digest\":\"");
    out_hex(r.digest, 32);
    Serial.print("\",");
  }
  Serial.print("\"us\":{");
  for (int p = 0; p < SC_PH_COUNT; p++)
    Serial.printf("%s\"%s\":%lu", p ? "," : "", kPhaseNames[p], (unsigned long)r.us[p]);
  Serial.print("},\"cyc\":{");
  for (int p = 0; p < SC_PH_COUNT; p++)
    Serial.printf("%s\"%s\":%lu", p ? "," : "", kPhaseNames[p], (unsigned long)r.cyc[p]);
  Serial.printf("},\"stack_peak\":%lu}\n", (unsigned long)(kWorkerStack - j.stack_free_min));

  // Display is updated only after the response has been sent.
  count(r.status);
  display_result(r, (size_t)n, g_counters);
}

static int cmp_u32(const void *a, const void *b) {
  uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
  return (x > y) - (x < y);
}

static void out_stats(const char *name, uint32_t *v, uint32_t n, bool comma) {
  qsort(v, n, sizeof(uint32_t), cmp_u32);
  uint64_t sum = 0;
  for (uint32_t i = 0; i < n; i++) sum += v[i];
  uint32_t p95 = v[(uint32_t)((n - 1) * 95 / 100)];
  uint32_t med = (n % 2) ? v[n / 2] : (uint32_t)(((uint64_t)v[n / 2 - 1] + v[n / 2]) / 2);
  Serial.printf("%s\"%s\":{\"min\":%lu,\"med\":%lu,\"mean\":%.1f,\"p95\":%lu,\"max\":%lu}",
                comma ? "," : "", name, (unsigned long)v[0], (unsigned long)med,
                (double)sum / n, (unsigned long)p95, (unsigned long)v[n - 1]);
}

static void cmd_bench(char *arg) {
  char *sp = strchr(arg, ' ');
  if (!sp) return out_error("BAD_ARGS");
  *sp = 0;
  long iters = strtol(arg, NULL, 10);
  if (iters < 1 || iters > (long)kBenchMaxN) return out_error("BAD_ARGS");
  long n = parse_hex(sp + 1, g_raw, kRawMax);
  if (n < 0) return out_error("BAD_HEX");

  static Job j;
  memset(&j, 0, sizeof(j));
  j.raw = g_raw;
  j.len = (size_t)n;
  j.n = (uint32_t)iters;
  j.approval = false;  // never wait for a human inside a benchmark
  bool ok = true;
  for (int p = 0; p < SC_PH_COUNT; p++)
    ok &= (j.cyc[p] = (uint32_t *)malloc(iters * sizeof(uint32_t))) != NULL;
  ok &= (j.us_total = (uint32_t *)malloc(iters * sizeof(uint32_t))) != NULL;
  size_t heap_before = heap_caps_get_free_size(MALLOC_CAP_8BIT);
  if (ok) ok = run_job(&j);

  if (ok) {
    Serial.printf("{\"bench\":{\"n\":%ld,\"len\":%ld,\"status\":\"%s\",\"reason\":\"%s\","
                  "\"cpu_mhz\":%lu,\"cyc\":{",
                  iters, n, sc_status_name(j.res.status), sc_reason_name(j.res.reason),
                  (unsigned long)getCpuFrequencyMhz());
    for (int p = 0; p < SC_PH_COUNT; p++) out_stats(kPhaseNames[p], j.cyc[p], j.n, p > 0);
    Serial.print("},");
    out_stats("us_total", j.us_total, j.n, false);
    Serial.printf(",\"stack_size\":%lu,\"stack_peak\":%lu,\"heap_free\":%u,\"heap_min_free\":%u}}\n",
                  (unsigned long)kWorkerStack, (unsigned long)(kWorkerStack - j.stack_free_min),
                  (unsigned)heap_before,
                  (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_8BIT));
  } else {
    out_error("NO_MEMORY");
  }
  for (int p = 0; p < SC_PH_COUNT; p++) free(j.cyc[p]);
  free(j.us_total);
  if (ok) display_bench(j.n, sc_status_name(j.res.status));
}

static void handle_line(char *line) {
  // trim trailing CR/spaces
  size_t n = strlen(line);
  while (n > 0 && (line[n - 1] == '\r' || line[n - 1] == ' ')) line[--n] = 0;
  if (n == 0) return;
  char *arg = strchr(line, ' ');
  if (arg) *arg++ = 0;
  else arg = line + n;  // empty string

  if (!strcmp(line, "PING")) Serial.print("{\"ok\":true}\n");
  else if (!strcmp(line, "INFO")) cmd_info();
  else if (!strcmp(line, "MEM")) cmd_mem();
  else if (!strcmp(line, "SIGN")) cmd_sign(arg);
  else if (!strcmp(line, "BENCH")) cmd_bench(arg);
  else out_error("UNKNOWN_COMMAND");
}

// ------------------------------------------------------------ setup/loop ----
void setup() {
#if !ARDUINO_USB_CDC_ON_BOOT
  Serial.setRxBufferSize(kLineMax + 64);
#endif
  Serial.begin(kBaud);
  setCpuFrequencyMhz(240);
  approval_init();

  uint8_t addr[20];
  if (sc_derive_address(kTestPrivKey, addr)) eip55(addr, g_addr);
  else strcpy(g_addr, "0x?");
  {  // full 32-byte ELF hash (esp_ota_get_app_elf_sha256 returns only 16 hex chars in this SDK config)
    const esp_app_desc_t *d = esp_ota_get_app_description();
    static const char *hx = "0123456789abcdef";
    for (int i = 0; i < 32; i++) {
      g_elf_sha[2 * i] = hx[d->app_elf_sha256[i] >> 4];
      g_elf_sha[2 * i + 1] = hx[d->app_elf_sha256[i] & 15];
    }
    g_elf_sha[64] = 0;
  }

  DisplayInfo info;
  info.board = BOARD_NAME;
  info.env = BUILD_ENV;
  info.label = CONFIG_LABEL;
  info.address = g_addr;
  info.model = SIGNER_MODEL;
  info.approval = APPROVAL_MODE;
  info.chain_id = POLICY_CHAIN_ID_DEC;
  info.max_value = POLICY_MAX_VALUE_DEC;
  info.allow_count = POLICY_ALLOW_COUNT;
  display_init(info);

  Serial.printf("# signer %s %s %s (%s) git %s%s ready, address %s\n", FW_VERSION, BOARD_NAME,
                BUILD_ENV, CONFIG_NAME, FW_GIT_REV, FW_GIT_DIRTY ? "-dirty" : "", g_addr);
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (g_line_overflow) {
        out_error("LINE_TOO_LONG");
      } else {
        g_line[g_line_len] = 0;
        handle_line(g_line);
      }
      g_line_len = 0;
      g_line_overflow = false;
    } else if (g_line_len < kLineMax) {
      g_line[g_line_len++] = c;
    } else {
      g_line_overflow = true;
    }
  }
  delay(1);
}

# 08 · Measurement method

## Quantities

| Quantity | Source | Unit |
|---|---|---|
| Phase time: `parse`, `policy`, `hash`, `sign` | CPU cycle counter (`ESP.getCycleCount()`) around each phase | cycles → µs at 240 MHz |
| `total` | sum of the phases (excludes human approval wait) | cycles / µs |
| Wall time | `esp_timer_get_time()` per run (`us_total` in BENCH) | µs |
| Stack peak | `16384 − uxTaskGetStackHighWaterMark()` of the fresh worker task | bytes |
| Heap | `heap_caps_get_free_size` / `get_minimum_free_size` (8-bit capable) | bytes |
| Flash, static RAM | ELF section sizes (`xtensa-*-elf-size -A`) | bytes |
| Per-library size | linker map (`firmware.map`) input sections, grouped by archive | bytes |

In the raw control `parse` is the length check. `policy` is 0 in `raw` and `m0`.

## Controls

- CPU fixed at 240 MHz (`board_build.f_cpu` and `setCpuFrequencyMhz(240)`); Wi-Fi and BT are never started.
- All timing is measured **on the device**. Serial transfer and host time are excluded.
- The display is redrawn only after the response is sent, never inside a timed region. `BENCH`
  only touches the display after all repetitions.
- Each request runs in a new task, so stack peaks are per request type.
- Same compiler flags in every build. `SIGNER_MODEL` and `FEE_CAP` are the only differences between
  `*_raw`, `*_m0`, `*_m1_nofee` (and later `*_m1`, `*_m2`).
- Boards powered from the host USB port directly; note anything unusual with `--note`.

## Procedure (per board)

1. `pio run -e <board>_m0 -t upload`
2. `python host/run_eval.py --port COMx --repeat 5` (outcomes + 5 timed runs per case)
3. `python host/bench.py --port COMx --n 200` (8 representative requests × 200 runs)
4. Repeat 1–3 for each configuration: `<board>_raw`, `<board>_m1_nofee` (later `_m1`, `_m2`), in the
   same order and with the same corpus file.
5. Once: `python host/collect_sizes.py`
6. `python host/analyze.py`

Optional: flash `<board>_m1_approval` and run `run_eval.py --category permitted --category disallowed`
while pressing BOOT, to record approval-mode outcomes. Its timings exclude the human wait.

## Reporting

- Report the **median** and **p95**. ECDSA signing has data-dependent loop counts, and FreeRTOS ticks
  and USB interrupts add rare outliers.
- **Check overhead** = median(`parse` + `policy`) per configuration (`m0`: parser only; `m1`: parser + policy). Also report it as a share of
  median `total`. Report the difference in median `total` between builds for the same permitted request.
- **Memory overhead** = stack peak difference between configurations for the same request (`m1` − `m0`, `m0` − `raw`); static RAM
  and flash deltas from `sizes.json`.
- State: board, chip revision, CPU MHz, ESP-IDF/Arduino version, firmware commit, n, date. `env.json`
  records these and `analyze.py` prints them under *Provenance*.

## Observed effects to account for

- **Flash cache.** Code and constants run from external flash through the cache. In `BENCH` on the DevKit,
  `parse + policy` takes about 6–9 µs on rejection paths, where the parser stays cached between
  repetitions. On the signing path it takes about 84–100 µs, because every repetition follows a 24 ms
  signature. The likely explanation is that the signature (with its ~30 KB precomputed table) evicts the
  parser from the cache. To test it, mark the parser `IRAM_ATTR` and re-measure. Report the signing-path
  number as the realistic cost: a real request usually follows a previous signature.
- **Code layout changes signing time between builds.** With the same signing code and inputs, the
  `sign` phase of P-recipient-0 has a BENCH median (n = 200) of 24.26 ms in `esp32_raw`, 24.38 ms in
  `esp32_m1_nofee`, and 31.81 ms in `esp32_m0`. In `m0` it also depends on the input (34.78 ms for
  D-chain-mainnet). This was measured on 2026-12-06 with firmware 0.2.0 at `ff3dab5-dirty`. The likely cause
  is flash-cache conflicts between the bignum code and the ~30 KB precomputed point table, which move
  with the link layout. This is not verified. Consequences: (1) compare the cost of checks by the
  `parse` and `policy` phases measured within a build, never by subtracting end-to-end totals of two
  builds; (2) before the final runs, either place the signing hot path in IRAM so that `sign` no longer
  depends on layout, or report the spread as a threat to validity. Decide this at Review 2.
- **Timer overhead.** Every phase boundary reads both clocks. The raw control's `parse` (a length
  check) measures about 4.6 µs, which is the floor for any phase.
- **Single-shot vs BENCH.** `run_eval.py` timings come from one request at a time with serial I/O in
  between, so they are colder than `BENCH` and somewhat higher. Use `BENCH` for the cost tables, and the
  `run_eval.py` timings to show the spread.

## Threats to validity

- The cycle counter is per core. The worker is pinned to the core it is created on, so counts stay consistent.
- `heap_min_free` is a boot-time minimum, not per request. The pipeline does not allocate, so per-request
  memory is the stack peak.
- The flash delta includes small app changes, such as printing the policy in `INFO`. The map breakdown
  separates `signer_core` from `app_src`.
- Two boards are not a population. Results describe these boards and this firmware.

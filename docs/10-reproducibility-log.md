# 10 · Reproducibility log

`run_eval.py` and `bench.py` write `env.json` next to every result: board, chip revision, CPU MHz,
ESP-IDF and Arduino versions, firmware version and build time, host Python and package versions, and
the git commit (with `-dirty` when uncommitted). Record what those files cannot see here, one row per session.

## Fixed software versions

| Component | Version | Where pinned |
|---|---|---|
| PlatformIO platform | espressif32 6.12.0 | `firmware/platformio.ini` |
| Arduino-ESP32 / ESP-IDF | 2.0.17 / 4.4.7 | via the platform |
| trezor-crypto | trezor-firmware `core/v2.13.1` (4289e23b) | `firmware/lib/trezor_crypto/VERSION` |
| TFT_eSPI | 2.5.43 | `firmware/platformio.ini` |
| Unity | 2.6.1 | installed by `pio test` |
| Corpus | seed 291, 300 fuzz cases | `host/gen_cases.py` |

## Hardware inventory

| Board | Marking / seller | MAC (`esptool.py chip_id`) | USB bridge | Notes |
|---|---|---|---|---|
| ESP32 DevKit V1 | | | CP2102 / CH340 | |
| ESP32-S3 Super Mini | | | native | |
| TFT | controller: ____ size: ____ | | | |

## Session log

| Date | Who | Board | Env | Command | Result folder | Host / cable / power | Notes |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

## Checklist before a measurement session

- [ ] `git status` clean, or note the reason (the commit is recorded as `-dirty`)
- [ ] `python host/gen_policy_header.py` run after the last `config/` change, then re-flashed
- [ ] `python -m pytest host/tests` passes
- [ ] `pio test -e <board>_test` passes on this board
- [ ] Board connected directly (no hub), laptop on mains power
- [ ] Serial monitor closed (only one program can open the port)

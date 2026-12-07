# 10 · Reproducibility log

`run_eval.py`, `bench.py` and `demo.py` write `env.json` / `demo.json` next to every result: board, chip
revision, CPU MHz, ESP-IDF and Arduino versions, host Python and package versions, the host git commit,
and the **build identity** reported by the device. Record what those files cannot see here, one row per
session.

## Build identity

| Field (`INFO`) | Meaning | Set by |
|---|---|---|
| `env` | PlatformIO environment, e.g. `esp32_m0` | `-DBUILD_ENV=$PIOENV` |
| `config`, `model`, `fee_cap` | configuration name used in `cases.jsonl`, `SIGNER_MODEL`, fee cap enforced | build flags |
| `git` | source commit of the build, `-dirty` if `firmware/` or `config/` had uncommitted changes | `firmware/scripts/build_id.py` |
| `elf_sha256` | SHA-256 of the exact `firmware.elf` that was flashed (stored in the app descriptor) | `firmware/scripts/elf_sha.py` |
| `policy.id` | first 16 hex of SHA-256 over the canonical policy values | `host/gen_policy_header.py` |

Before every run the host refuses to start if the configuration, test key or policy differs from
`config/`, and reports whether `elf_sha256` equals the SHA-256 of
`firmware/.pio/build/<env>/firmware.elf` ("matches the local build"). Final measurements use a clean
commit: `git` without `-dirty` and a matching local build.

## Fixed software versions

| Component | Version | Where pinned |
|---|---|---|
| PlatformIO platform | espressif32 6.12.0 | `firmware/platformio.ini` |
| Arduino-ESP32 / ESP-IDF | 2.0.17 / 4.4.7 | via the platform |
| trezor-crypto | trezor-firmware `core/v2.13.1` (4289e23b) | `firmware/lib/trezor_crypto/VERSION` |
| TFT_eSPI | 2.5.43 | `firmware/platformio.ini` |
| Unity | 2.6.1 | installed by `pio test` |
| Corpus | seed 291, 300 fuzz cases, 418 cases | `host/gen_cases.py` |
| Policy | id `6fc1bd41c72514e6` | `config/policy.json` |

## Hardware inventory

| Board | Marking / seller | MAC (`esptool.py chip_id`) | USB bridge | Notes |
|---|---|---|---|---|
| ESP32 DevKit V1 | ESP32-D0WDQ6 rev 1 (WROOM-32) | b4:8a:0a:b3:65:80 | CP2102 (COM6 on the main laptop) | primary board |
| ESP32-S3 Super Mini | ESP32-S3FH4R2 | | native | replication |
| TFT | controller: ILI9341, size: 2.4" 240×320 "TFT SPI 240X320 V1.3" | | | J1 open, VCC from 5 V |

## Session log

| Date | Who | Board | Env | Command | Result folder | Host / cable / power | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-05 | Claude (for the team) | DevKit | `esp32_policy`, `esp32_signonly` | run_eval ×5, bench | `20261205-*` | main laptop, COM6 | pilot, fw 0.1.0, no build identity |
| 2026-12-06 | Claude (for the team) | DevKit | `esp32_m0`, `esp32_raw`, `esp32_m1_nofee` | demo, run_eval ×5 (m0), bench | `20261206-*` | main laptop, COM6 | uncommitted tree (`ff3dab5-dirty`); superseded |
| 2026-12-07 | Claude (for the team) | DevKit | `esp32_test`, `esp32_m0`, `esp32_raw`, `esp32_m1_nofee` | pio test, demo, run_eval ×5, bench n=200 | `20261207-*` | main laptop, COM6, direct USB | Review 1 evidence, commit `2c31e7c` clean; one upload "Connecting" failure, retried |

## Checklist before a measurement session

- [ ] `git status` clean, or note the reason (the commit is recorded as `-dirty`)
- [ ] `python host/gen_policy_header.py` run after the last `config/` change, then re-flashed
- [ ] `python -m pytest host/tests` passes
- [ ] `pio test -e <board>_test` passes on this board
- [ ] Board connected directly (no hub), laptop on mains power
- [ ] Serial monitor closed (only one program can open the port)

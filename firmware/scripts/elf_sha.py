"""PlatformIO post-script: store the ELF's SHA-256 in the app descriptor.

ESP-IDF projects pass --elf-sha256-offset 0xb0 to esptool elf2image; the Arduino
builder does not. With it, esp_ota_get_app_elf_sha256() on the device returns the
SHA-256 of the exact firmware.elf that was flashed, which the host compares with
the local build (docs/10-reproducibility-log.md).
"""

import copy

Import("env")  # noqa: F821  (SCons)

builder = env["BUILDERS"]["ElfToBin"]  # noqa: F821
action = copy.deepcopy(builder.action)
if "--elf-sha256-offset" not in action.cmd_list:
    action.cmd_list = action.cmd_list.replace("elf2image", "elf2image --elf-sha256-offset 0xb0", 1)
    builder.action = action

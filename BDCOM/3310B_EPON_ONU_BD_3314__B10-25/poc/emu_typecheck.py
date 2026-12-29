#!/usr/bin/env python3
"""Run the vendor Boot ROM update check rom_update_check() 0x8401F4E0 (Unicorn, MIPS32 BE).

It is the only gate before `copy tftp: rom:` erases the Boot ROM (sole caller: 0x84021918).
It compares the switch type (u16 at nested BDCO header + 0x3E) and the hardware version (u8 at + 0x2F)
of the uploaded rom.bin with the device's own values; on a mismatch it prints a y/n prompt and
continues on 'y'/'Y'. The device values (0x8402ACA0 / 0x8402ACD0) and the console line reader
(0x840979DC) are stand-ins; the comparisons, the prompt loop and the return codes are vendor code.

usage: emu_typecheck.py <bootstrap.bin> <rom.bin> [--json out.json]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootemu
from bootemu import BootRom

NEW_TYPE, NEW_HW = 0x10E5, 0x00      # values stored in the vendor rom.bin (nested header at +0x10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bootstrap")
    ap.add_argument("rom")
    ap.add_argument("--json")
    a = ap.parse_args()
    boot, rom = Path(a.bootstrap).read_bytes(), Path(a.rom).read_bytes()
    br = BootRom(boot)
    print(f"bootstrap.bin sha256={hashlib.sha256(boot).hexdigest()}; rom.bin {len(rom)} bytes "
          f"sha256={hashlib.sha256(rom).hexdigest()} (vendor Boot ROM module, file 0x50C9CB..)")
    print(f"vendor code under test: {bootemu.TYPECHECK:#x}; stand-ins: header offset {bootemu.HDR_OFF:#x}->0x10, "
          f"device switch type {bootemu.GET_TYPE:#x}, device hw version {bootemu.GET_HW:#x}, "
          f"console line reader {bootemu.READLINE:#x} (supplies the typed answer), printf/putchar captured")
    cases = [("match / match (no prompt)", NEW_TYPE, NEW_HW, b""),
             ("switch type mismatch, operator answers n", 0x1234, NEW_HW, b"n"),
             ("switch type mismatch, operator answers y", 0x1234, NEW_HW, b"y"),
             ("hw version mismatch, operator answers n", NEW_TYPE, 0x01, b"n"),
             ("hw version mismatch, operator answers y", NEW_TYPE, 0x01, b"y")]
    rows = []
    for label, lt, lh, ans in cases:
        r = br.typecheck(rom, lt, lh, ans)
        r["case"] = label
        rows.append(r)
        print(f"\n--- {label}")
        print(f"device: switch type {r['local_switch_type']} hw {r['local_hw_version']} | rom.bin: switch type "
              f"{r['new_switch_type']} hw {r['new_hw_version']} | typed answer: {r['answer']!r}")
        for line in r["console"]:
            print(f"  console: {line}")
        print(f"  rc = {r['rc']}")
    if a.json:
        Path(a.json).write_text(json.dumps({"bootstrap_sha256": hashlib.sha256(boot).hexdigest(),
                                            "rom_sha256": hashlib.sha256(rom).hexdigest(), "rows": rows}, indent=1) + "\n")
        print("\nwrote", a.json)


if __name__ == "__main__":
    main()

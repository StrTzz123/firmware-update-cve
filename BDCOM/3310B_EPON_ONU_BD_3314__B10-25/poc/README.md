# PoC — BDCOM 3310B EPON ONU (BD_3314), firmware B10-25

Static and dynamic verification of the Boot ROM update path. The vendor file is only read; all scratch goes to a directory of your choice.

```sh
# needs ~/.conda/envs/iotverify/bin/python (unicorn 2.1.4, capstone 5); about 3 minutes
bash poc/reproduce.sh <BD_3314_10.1.0B_63244_05052_2019.bin> <scratch_dir> poc/evidence
# screenshots (reads poc/evidence, writes image/*.png with tools/shot/shot.py)
~/.conda/envs/iotverify/bin/python -I poc/make_shots.py <report_dir>
```

| step | script | what it does | evidence |
|---|---|---|---|
| 1 | `unpack_bdco.py` | splits the `BDCO` v3 container, recomputes both CRC values with `zlib`, inflates the Boot ROM application (`bootstrap.bin`) with `zlib`, expands the 510 blocks with the vendor decoder `0x8400D0D4` under Unicorn → `system.bin` | `unpack.log` |
| 2 | `craft_images.py` | patches the `Password: ` prompt in `system.bin`, re-encodes block 423 as a verbatim block, fixes the length fields and builds three variants (CRC values stale / block CRC redone / both redone) | `craft.log`, `manifest.json` in `<scratch>/images` |
| 3 | `emu_loader.py` | runs the vendor `load_image()` `0x8400AB60` on the four images | `emu_loader.log`, `emu_loader.json` |
| 4 | `emu_typecheck.py` | runs the vendor `rom_update_check()` `0x8401F4E0` on the vendor `rom.bin` with matching / mismatching device values and `y` / `n` answers | `emu_typecheck.log`, `emu_typecheck.json` |
| 5 | `verify_static.py` | header layout, CRC tables, call sites, crypto scan, strings, cross-references, CVSS; capstone listing of the functions | `static_verify.txt`, `bootrom_disasm.txt` |

`bootemu.py` is the shared Unicorn harness (MIPS32 BE, kseg0 mapped through its physical alias). The vendor code under test is never
patched. Stand-ins, all listed at the top of `emu_loader.log`:

| address | stand-in for |
|---|---|
| `0x84042C54`, `0x84040A98`, `0x84040C4C` | `open` / `read` / `seek` of the flash file system — serve the image file from memory |
| `0x840A20F4`, `0x840A2104` | memory-pool `malloc` / `free` — free-list allocator |
| `0x84029E0C`, `0x840527F4`, `0x8404EA70` | `printf` (two wrappers) and `putchar` — output captured |
| `0x8402F7A0`, `0x840255B0`, `0x840B237C`, `0x84028BC8` | BSP hook wrappers / board init / getter — return 0 |
| `0x8413F580`, `0x840FA820` | global pointers set by boot code — point to zeroed scratch memory |
| `0x8402B99C`, `0x8402ACA0`, `0x8402ACD0`, `0x840979DC` | (`emu_typecheck.py` only) header offset, device switch type, device hardware version, console line reader |

Expected results: `vendor_image.bin` → ACCEPTED, `tampered_stale.bin` → `Error: Block checksum error.`, `tampered_blockcrc.bin` →
`Error: Checksum error, calculated=845c4d6c, file=ce0d7aec.`, `tampered_recrc.bin` → ACCEPTED with the modified image in RAM;
`rom_update_check()` → 0, -2, 0, -3, 0 for the five cases. The SHA-256 values of the generated images depend only on the vendor file
and are printed by `craft_images.py`.

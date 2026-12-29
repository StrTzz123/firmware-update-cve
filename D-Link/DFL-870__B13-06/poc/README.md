# Reproduction material for B13-06 (D-Link DFL-870, cOS Core FPKG signature bypass)

All scripts use the Python standard library only. `<IMG>` is the official upgrade image
`D-Link-DFL-870-2.27.32.05-upgrade.img` (SHA-256 `eb390905b38916c33ae71a652311c51c87d643f657517259384f116b17415fce`).

| File | Purpose |
|---|---|
| `extract_fwcore.py` | splits the top-level FPKG sections and decompresses `fwcore.cfx` to `ext/fwcore.pe` (PE32 i386) |
| `repro_sig.py` | offline reproduction of the official RSA-2048/SHA-1 signature and of the device CRC |
| `craft_pkg.py` | builds the forged packages (`pkgs/*.fpkg`) and the tampered official image |
| `pkg_entries.py` | lists the entries of a package with length and SHA-256 |
| `pe_info.py` | PE32 header / section / import dumper used for the static analysis |
| `emu_fwcore.c` | freestanding i386 harness: maps `fwcore.cfx` at 0x10000000, fakes a cOS memory handle, calls the real verifier 0x1075CBA0 and installer 0x1075D820 |
| `run_matrix.sh` | runs the nine emulation cases under `qemu-i386` and compares payload hashes |
| `pkg_forged_type2.fpkg` | the forged package: type 2, no signature entry, attacker `fwcore.cfx` / `fwloader.cfx` / `bootmenu.cfx` (inert MZ stubs with a text marker) |

## Steps

```sh
mkdir -p _work && cd _work && cp -r ../poc/* .
python3 -I extract_fwcore.py <IMG> .
python3 -I repro_sig.py <IMG> ext/fwcore.pe
clang --target=i386-linux-gnu -O1 -fno-builtin -nostdlib -static -fuse-ld=lld -o emu_fwcore emu_fwcore.c
python3 -I craft_pkg.py <IMG> pkgs
./run_matrix.sh | tee emu_runs.log
```

Expected: cases 1, 3, 6, 7 accepted by the verifier; cases 2, 4, 5 rejected (0xC9, 0xC9, 0xCA);
case 8 writes the three forged files to the fake flash with matching SHA-256; case 9 writes the
official entries. `run_matrix.sh` copies `<IMG>` to `pkgs/pkg_official.img` and needs about 100 MB
of RAM for the guest heap.

## What the harness fakes

- the 39 `FWLoader.cfx` imports (never called on these paths; `MallocHigh`/`FreeHigh` are backed by a bump allocator),
- the cOS memory handle that serves the package bytes (callback mode of the vendor's own handle API),
- the runtime device identity (vendor class, model strings) in BSS globals,
- for the installer run only: the cOS file API and the free-space query (in-memory flash VFS seeded with the real file sizes).

The verifier, the installer, the handle lock/read/release routines, all package parsing and the
`odm.tmp` staging logic are the vendor's own code, executed by `qemu-i386`.

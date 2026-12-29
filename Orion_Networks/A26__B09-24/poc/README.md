# B09-24 — Orion Networks A26 7.0.3.5(R0203.0032): PoC and emulation sources

Everything below was run on the analysis server (Python 3 standard library, clang, pyelftools,
`qemu-mips` / `qemu-system-mips` 10.2.1, bubblewrap). Paths are relative to the report directory.

## 1. Unpack the firmware (read-only)

```sh
python3 -I poc/analyze/unpack.py  'downloads/batch_09/orion/Orion_A26_7.0.3.5(R0203.0032).zip' _work/unpack
python3 -I poc/analyze/unpack2.py _work/unpack      # -> _work/unpack/{nos.img,boot.rom,kernel.bin,rootfs.cpio,rootfs/,nos}
```

`unpack.py` also shows that the vendor header field at +0x10 is the zlib CRC32 of bytes 0x100..EOF.
Static helpers: `poc/analyze/syms.py nos <regex>`, `dis.py nos <start> <end>` (MIPS32 disassembly
with symbol/GOT/string annotation), `xref.py nos <functions>` (direct + GOT-indirect callers),
`optrule.py nos` (the fs rule table `optRuleTbl`), `got.py`, `jt.py` (jump tables).

## 2. Forge an image

```sh
python3 -I poc/forge_nos_img.py _work/unpack/nos.img nos_forged.img                 # backdoored, all CRCs valid
python3 -I poc/forge_nos_img.py _work/unpack/nos.img nos_forged_stalecrc.img --stale-crc   # control: CRC field not recomputed
python3 -I poc/forge_nos_img.py _work/unpack/nos.img nos_forged_badmagic.img --break-magic  # control: magic at +0x60 changed
```

## 3. Level 2 — vendor gate under qemu-user

```sh
PYTHON=~/.conda/envs/iotverify/bin/python poc/emu/run_l2.sh "$PWD" _work/unpack _work/img _work/l2
```

`run_l2.sh` compiles `emu/drv.c` (MIPS32 BE), links it with `emu/make_drv.py` into a scratch copy
of `nos` (`_work/l2/nos_drv`: driver placed over unused OpenSSL hardware-engine functions at
0x89C130, `e_entry` repointed) and runs it under `qemu-mips` with the firmware's glibc inside a
`bwrap` jail (no network, read-only file system). Logs: `_work/l2/l2_gate.txt`,
`_work/l2/l2_impl.txt` — the copies used in the report are in `emu/logs/`.
Notes: the file must have the execute bit (qemu-user returns ENOEXEC otherwise); the vendor's
`printf()` output is only visible on a pty, hence the `script` wrapper.

## 4. Full-system QEMU — boot the forged initramfs

```sh
python3 poc/emu/fs_boot.py _work/unpack/nos.img      original _work/fs
python3 poc/emu/fs_boot.py _work/img/nos_forged.img  forged   _work/fs
```

Boots the image's initramfs in `qemu-system-mips -M malta` with the stock
`~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` kernel and an observer cpio, waits for
`=== WATCH DONE ===` on the serial console and terminates the VM. Logs: `_work/fs/console-*.log`
(copies in `emu/logs/`).

## 5. Screenshots

`image/*.png` were rendered with `tools/shot/shot.py` from the disassembly (`dis.py` output) and
from the logs in `emu/logs/`; blank lines and the repeated `drv=…` / `Match opt rule …` debug
lines of the vendor's own `fsFileOptGet` were removed from the log images.

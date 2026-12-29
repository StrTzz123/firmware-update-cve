# B10-30 PoC — TRENDnet TEW-929DRU 1.0.0.15: unsigned firmware update chain

```
poc/reproduce.sh <TEW-929DRU_v1.0.0.15.bin> [workdir]     # default workdir ./_work/repro, ~65 s, needs the
                                                          # conda env (unsquashfs, mksquashfs), gcc, bwrap, qemu-aarch64
```

Steps: unpack (FIT → UBI → SquashFS) → plant a backdoor in `/etc/rc.local` → rebuild the SquashFS with stock
`mksquashfs` → forge the update container (new CRC-32/MPEG-2 in the 18-byte header, refreshed FIT crc32 values)
→ build a read-only `qemu-aarch64` jail from the extracted rootfs → run the vendor verification chain on three
images.

| file | purpose |
|---|---|
| `fit_tool.py` | parse / extract / repack the FIT and UBI containers (`inspect`, `extract`, `repack`) |
| `plant_backdoor.py` | append the PoC lines to `etc/rc.local` of the extracted rootfs |
| `forge_image.py` | put a new rootfs SquashFS into the `ubi_rootfs` volume and rebuild the header (`--stale-copy` = negative control) |
| `emu/xh.c` | static x86-64 trampoline that runs guest ELFs under `qemu-aarch64` (no binfmt_misc needed) |
| `emu/jail_front.py`, `emu/build_jail.sh` | turn a copy of the rootfs into the trampoline jail |
| `emu/jail_run.sh` | bwrap wrapper: own pid/net/ipc/uts namespaces, read-only root, no host `/proc` |
| `emu/poc_case.sh`, `emu/run_cases.sh` | run `um_handle_header remove image` / `sysupgrade -T` / `dumpimage -c` on one image, store transcripts |
| `evidence/` | transcripts and logs of the recorded run (2026-12-29, host manakaao, qemu-aarch64 10.2.1) |

Jail caveats (documented in the report): `um_art` (reads the board id from the ART flash partition) is replaced by a
stand-in printing `0x013501`, `/tmp/sysinfo/board_name` is set to `AP-MP03.5-C1_256M16_DDR3`, and there is no MTD, so
nothing is flashed; `sysupgrade -T` is the vendor's own test mode and stops after `platform_check_image`.

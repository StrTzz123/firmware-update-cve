# B15-24 PoC — Flyingvoice P23G / FVUIADV_7628 V0.13.9.2 (unsigned firmware update)

All work is done on extracted files only; nothing here talks to a device.

| File | Purpose |
|---|---|
| `forge_image.py` | `info` prints the header fields and recomputes the header CRC-16; `forge <vendor.bin> <rootfs> <extra_dir> <out.bin>` rebuilds the SquashFS (mksquashfs, xz, 256 KiB blocks, original offset; optional `--signature <product_id>`) with the attacker's files and re-stamps `APP=<off> <size> <crc16> <ver>`; `nocrc` and `badmagic` build the negative controls. |
| `marker/etc_ro/rc.d/S97lab_marker` | the only file added to the rootfs: executed as root by `/etc_ro/rcS` at boot, writes `/lab_pwned_marker`. |
| `emu/run_qemu_user.sh` | Level 2: unmodified `sbin/mtd_op` under `qemu-mipsel` in a bubblewrap jail (`run_qemu_user.sh <rootfs> <images> <log>`). |
| `emu/qemu_user_mtd_op.log` | Output of that run for `orig.bin`, `forged.bin`, `forged_nocrc.bin`, `badmagic.bin`. |
| `emu/devmgr_shim.c` | Lab stand-in preloaded into the emulated guest: answers `dev_manager_status_get/_set` (device-manager driver cannot load on the substitute kernel) and re-routes `syslog()` to stderr. Contains no verification logic. |
| `emu/poc.sh`, `emu/begin.sh`, `emu/mkinitrd.py`, `emu/run_vm.py`, `emu/netns_run.sh` | Level 1: vendor rootfs as initramfs on `qemu-system-mipsel -M malta` (Debian 4.19 Malta kernel), one VM inside a loopback-only network namespace that also serves the test images to the guest. |
| `emu/fullsystem_run4_poc.log`, `emu/fullsystem_run1_no_stand-in_poc.log` | Guest-side driver logs (serial port 1) of the final run with the shim and of a run without any stand-in. |
| `emu/fullsystem_qemu.cmd`, `emu/fullsystem_run4_run.json` | Exact QEMU command line and timing of the final run. |

Steps (Level 2): `unzip` the vendor package -> `unsquashfs -o 2043057 -d <work>/rootfs <vendor.bin>` (as a normal user `/dev/console`
is not recreated; `forge` adds it back with a mksquashfs pseudo definition) -> generate `<work>/img/{orig,forged,forged_nocrc,badmagic}.bin`
with `python3 poc/forge_image.py` -> `bash poc/emu/run_qemu_user.sh <work>/rootfs <work>/img log`.
For Level 1 full-system QEMU: also copy `poc/emu/{begin.sh,poc.sh}` into `<work>/emu/`, cross-compile `poc/emu/devmgr_shim.c`
to `<work>/emu/devmgr_shim.so` (same `clang --target=mipsel-linux-musl ...` flags as in `run_qemu_user.sh`), then run
`python3 poc/emu/mkinitrd.py <work> <work>/emu/poc.cpio.gz` and `bash poc/emu/netns_run.sh <work> run_repro 400`. The forged image is accepted by every gate that does not need
flash; the CRC-16 comparison and the flash write were not reached in emulation (see the report's Emulation Verification).

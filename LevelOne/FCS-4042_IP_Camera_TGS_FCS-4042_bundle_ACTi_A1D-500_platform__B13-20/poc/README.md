# PoC — B13-20, LevelOne FCS-4042 (ACTi A1D-500 platform), unsigned firmware update

Authorized lab use only. The scripts never touch anything unless you point them at a device you own.

| File | Purpose |
|---|---|
| `build_evil_pkg.py <out.tgz> [marker]` | builds an attacker update package (tar.gz): arbitrary `bootpImage.ub`, `version.conf` with the platform prefix `A1D-500-V6`, and `fw_upg_patch/fw_upg_patch.sh`, which `/etc/init.d/firmware:109-113` runs as root |
| `http_upload.py <host> <port> <pkg.tgz> [user pwd]` | sends the package to `POST /cgi-bin/cmd/update?FIRMWARE_SAVE` as the vendor form does (multipart, part `URL_FIRMWARE_IMAGE`), by default without credentials |
| `emu/prep_guest.sh` | builds the initramfs from the extracted 6.17.02 rootfs (vendor files untouched except `inittab` console/devtmpfs lines; adds `/lab` helpers and NAND-tool stubs) |
| `emu/run_vm_poc.py <report_dir> <out_dir>` | boots one QEMU VM (`-M virt`, Cortex-A15, TCG, `restrict=on` user networking, `guestfwd` to a stand-in HTTP server), runs phase 1 (updater with attacker packages), phase 2 (auto-upgrade chain over HTTP) and the HTTP entry probes, and writes all raw logs to `<out_dir>` |
| `emu/guest/lab/poc/phase[12].sh`, `emu/guest/lab/stub/*` | PoC steps executed inside the guest and the recording stubs for `nandwrite`, `flash_eraseall`, `fw_setenv`, `fw_printenv` |
| `emu/logs/` | raw logs of the evidence run: `qemu.cmd`, `console.log`, `run.log`, `http_server.log`, `http_probes.txt`, `*.http`, `phase[12]_guest.log`, `http_entry_guest_console.txt` |

Reproduce the emulation: extract the rootfs (`A1D-500-V6.17.02-AC.upg` → tar → `bootpImage.ub` → gzip ramdisk → ext2 → `debugfs -R "rdump / <dir>"`),
then `cd poc/emu && bash prep_guest.sh <report_dir> <rootfs_dir> . && python3 run_vm_poc.py <report_dir> <out_dir>` (about 2.5 minutes).

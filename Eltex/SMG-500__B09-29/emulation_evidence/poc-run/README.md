# poc-run — forged-update PoC in full-system QEMU (2026-12-29 09:26-09:29 CST)

Two boots of the vendor kernel/initrd on `qemu-system-aarch64 -M virt` against one emulated eMMC (qcow2 overlay over the
4-partition disk built by `poc/emu/build_lab.sh`). Only the guest hook `/verify-init` was added to the initrd copy; the vendor
`/sbin/init`, `/etc/init.d/*` and `/usr/local/scripts/test_firmware` are unmodified.

| File | Content |
|---|---|
| `run.log` | driver output: QEMU pids, boot durations, "no B09-29 QEMU left" |
| `boot1/qemu.cmd` | exact QEMU command line (boot 1) |
| `boot1/observer.log` | guest hook transcript on the virtio console (both test_firmware runs, state after the update) |
| `boot1/console.log` | PL011 serial log (vendor boot, `test_firmware ... drop_caches`, `reboot: Restarting system`) |
| `boot2/observer.log`, `boot2/console.log`, `boot2/qemu.cmd` | second boot on the updated disk: rc.params ran the attacker-modified installer |
| `packages.txt`, `pkgs.md5` | hashes of the two forged packages and of the patched `fs/install` |

Commands (from the report directory): `bash poc/emu/build_lab.sh <firmware.bin> _work/lab _work/pkgs poc/emu` and
`python3 poc/emu/run_poc.py _work/lab _work/run1`.

`diag-snmpd.log` (2026-12-29 09:39 CST): diagnostic boot showing that the vendor SNMP agent started by inittab runs in the
lab without any socket (no `:161` in `/proc/net/udp`, no socket descriptors; a second instance started by hand also opens
none) — the reason the SNMP trigger could not be exercised in QEMU. The documented PoC commands were re-run once more
verbatim with relative paths from a clean directory (same result).

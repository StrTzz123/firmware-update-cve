# Vendor upgrader runs inside the full-system VM (report pass, 2026-12-29)

Two boots of `qemu-system-arm -M virt -cpu cortex-a15` with the firmware rootfs as initramfs
(the same "compat" set-up Codex used, see `../README_run.md`). The unmodified vendor program
`/basic/bin/upgrader` (sha256 `30d0b73d8654…`) was run once per image; every line below is from the
serial console of that boot.

| run | images (in order) | outcome |
|---|---|---|
| `r3-tests` | 2_name_only_nofix, 3_name_fix_tapr, 1_pristine, 4_name_xor_collision | 2 rejected (ID -91), 3 rejected (ID -92), 1 accepted → burn flash; the log of image 4 was lost because the accepted run before it stopped `syslogd` |
| `r4-final` | 4_name_xor_collision, 5_name_restamp_xor32, 2_name_only_nofix | 4 accepted → burn flash, 5 accepted → burn flash, 2 rejected (ID -91) |

Per run: `console.txt` (raw serial console, CR removed), `qemu.cmd` (command line), `build.info`
(kernel, lab files and image hashes), `guest-start.sh` / `guest-test.sh` exactly as packed into that boot,
and start/end timestamps. `*.filtered.txt` are the grep-filtered excerpts shown in `image/4_emulation.png`
and `image/5_emulation.png` (syslog facility/level tags stripped, nothing else changed).

Stand-ins for hardware that QEMU virt lacks (no vendor file modified): regular file `/dev/configdata`,
`/proc` over-mounted with a symlink farm + regular `/proc/flash_uniqid`, `devinfo -s deviceid 60.0.0.0.0.0.0.0`,
`/tmp/reboot` blocked, `syslogd -O /dev/console`. No `/dev/mtd*` exists, so "accepted" images stop at
`burn flash failed!`.

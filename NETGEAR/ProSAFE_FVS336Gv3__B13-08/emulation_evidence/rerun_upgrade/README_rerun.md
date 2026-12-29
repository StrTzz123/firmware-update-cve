# B13-08 · NETGEAR FVS336Gv3 4.3.3-6 — upgrade PoC rerun (report agent, 2026-12-28 23:02–23:20 CST)

This directory holds the full-system QEMU run that exercises the firmware update chain. It was
produced by the report agent on top of the Codex boot recipe (`../README_run.md`, try11): same
patched QEMU 10.2.1 (`mips64-softmmu`, MIPS64R2-generic with INSN_OCTEON + CP0C3_ULRI, `$26`
thread-pointer mirror on `eret`), same Debian `vmlinux-4.19.0-21-5kc-malta`, same guest image
(vendor base rootfs from the kernel's built-in initramfs + the CramFS app partition at
`/pfrm2.0` + `lab/umi.so` ENODEV stub + `libocteon.so` ENGINE shim + the three diagnostic edits
in `sbin/rc`, `sqliteInit`, `sslvpnInit`). No vendor binary or vendor script of the update chain
was modified. Two lab additions were made:

1. **RAM flash** — five tmpfs files → `/dev/loop0-4` → `block2mtd` (64 KiB erase size) = `/dev/mtd0..4`
   (mtd2 = 32 MiB "app" partition), so the unmodified vendor `/pfrm2.0/bin/mtd_debug` really issues
   MEMERASE/MEMWRITE and the partition can be read back.
2. **`/sbin/reboot` stub** that only logs the vendor call, so the guest can be inspected afterwards.

Execution stayed on the server (`manakaao`), scratch in `<report_dir>/_work/` (deleted), one VM at a
time, `restrict=on` slirp, nothing sent to a real device or network.

## Files
- `argv.txt`, `qemu.exit`, `ports.json` — QEMU command line of the final run (run5) and its end state.
- `console.log` — guest kernel/vendor console (ttyS0) of run5: block2mtd registration, vendor boot
  up to `/sbin/rc complete` and `FVS336GV3 login:`.
- `lab_channel.log` — verbatim bytes of the lab command channel (second serial port = root shell).
- `transcript.txt` — the same log with the terminal echo of the uploaded script removed and runs of
  Malta diagnostics (`/proc/octeon_info`, `gpiowrite`) collapsed into marked lines; line numbers of
  `image/4_emulation.png` and `image/5_emulation.png` refer to this file.
- `web_frontend_attempt_run4.txt` — the attempt to drive the real browser path (HTTPS login +
  multipart upload); the vendor CGI logs `Login Successful for geardomain user admin(Admin)` and then
  dies with SIGSEGV in `libmips64-octeonmips64-octeon-linux-gnu-umi.so` (no UMI hardware on Malta),
  so no session cookie is returned and the upload cannot be sent over HTTP in this emulator.
- `commands.sh` — host-side replay sequence.

## Observed (run5, transcript.txt)
- `netstat`: vendor `/pfrm2.0/sslvpn/bin/httpd` (PID 423) listens on 80 and 443; `/proc/mtd` lists mtd0–mtd4.
- forged image `/tmp/upload/labpoc`: 1,168,024 bytes = 64-byte `NS01LTPA…` header + 24 marker lines
  `PWNED-FVS336Gv3-UNSIGNED-IMAGE-…` + a copy of the vendor BusyBox; md5 of bytes after the header
  `4be6adc062db561d0ee0a509979c1089`.
- `firmware.upgrade()` without admin session → `ACCESS_DENIED ADMIN_REQD` (nothing executed).
- with `ACCESS_LEVEL=0` (what the web framework sets for a logged-in administrator): `mtd_debug`
  prints `Erased 30539776 bytes from address 0x00000000 in flash` (= `flashappimage` line 7,
  `erase /dev/mtd2 0 0x1d20000`), the function returns `0`, `/sbin/reboot -d 10` is logged,
  `/mnt/tmpfs/` holds the staged `upgrade`, `upgradePrep.sh`, `upgradeCustom.sh`, `flashappimage`.
- read back: first 1,167,960 bytes of `/dev/mtd2` have md5 `4be6adc062db561d0ee0a509979c1089`
  (identical to the forged payload) and start with the `PWNED-…` marker lines.

## Limits
- The HTTP front-end (`cgilua/post.lua` upload → `settings_backup.htm`) was not exercised end to end
  (CGI crash above); the PoC starts at `firmware.upgrade()`, i.e. `settings_backup.htm:20`.
- No real flash, bootloader or Octeon crypto/UMI hardware: the boot-time behaviour of the vendor
  bootloader is still unknown; `dmesg | grep -c SIGSEGV` printed `1` after this boot (a vendor
  process crashing in the lab environment; which process was not captured in this run).
- Vendor quirks visible in the log: `setmd bootflag` prints its usage (this build has no `bootflag`
  option), `upgradePrep.sh` cannot find `/pfrm2.0/var.default/httpd.sh`, `ledctrl`/`gpiowrite`
  diagnostics; none of them stops the flash write.

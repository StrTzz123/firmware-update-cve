# LigoWave LigoBASE PTMP (MA-1) — Unauthenticated `factoryd` TCP/7777 service: root command execution and firmware-update trigger for any network client

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-78 (Improper Neutralization of Special Elements used in an OS Command — network input passed to `popen()`); also CWE-306 (Missing Authentication for Critical Function), CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` — AC:H because the listener only exists in calibration/ATAS mode; for a device in that state the exploit itself is trivial (AC:L would be 9.8) |
| Affected firmware | `LigoBASE_PTMP.MA-1.v7.55-1.47069.img` (PTMP.MA-1.v7.55-1.47069, built 2017-08-30) |
| SHA-256 | `9572304dd37a7a573a443b481253095c25fd29f797511441a44174067879a2ab` |
| Vendor | LigoWave |
| Firmware ID | B07-08 |
| Report date | 2026-12-29 |

## Summary
The production-service daemon `factoryd` (an applet of the multi-call binary `/usr/sbin/utilbox`) listens on
TCP port 7777 and is started as root whenever the device boots in calibration mode (product default
configuration or licence missing, CALIBRATION flag set) or with ATAS mode enabled. It accepts every TCP
connection without asking for any credential. Any chunk a client sends that does not start with one of
the binary magic words is passed unchanged to `popen()` (`/bin/sh -c <text>`), and the output is streamed
back to the client. Binary frames of the same service give the client an arbitrary file write
(`WPUT`) and a built-in `upgrade` command that runs the vendor firmware updater `/usr/sbin/fwupdate`
on a file the client staged at `/tmp/fwupdate.bin`. A network-adjacent attacker therefore obtains a
root shell on the device and can make it flash an attacker-built image, which the updater accepts
without any signature check (original B07-08 verdict: NO_VERIFY).

## Vulnerability Details
**Firmware layout.** 64-byte uImage header (name `PTMP.MA-1.v7.55-1.47069`) → UBI image (PEB 0x20000) → static
volume `rootfs` (UBIFS, 888 entries; ARMv7-A little-endian EABI5, uClibc 0.9.33.2, Linux 3.2.36).
`/usr/sbin/factoryd` is a symlink to `/usr/sbin/utilbox` (241,724 bytes, sha256
`860fdd173945dbb206dd5170774f38c2678388394a922c6b08f4bad90f33b98a`, stripped); the applet table at 0x4a860 maps
`factoryd → 0x100c4` and `fwupdate → 0x11f74`. All addresses below are virtual addresses of `utilbox`.

**Listener (applet main 0x100c4).** `getopt("aAcCpPdhtsSeEfF:qQ:")`; port 7777 (global 0x49560 = 0x1e61);
with `-d`: `daemon(0,0)` at 0x105e4, `getaddrinfo` 0x10690, `bind` 0x10720, `listen` 0x10754 (backlog 5) for
AF_INET and AF_INET6, then the message `factoryd: listening on port %d` (0x107f0).

**Client handler 0xf53c.** `accept()` at 0xf570, `fork()` at 0xf5b0 — one child per connection, parent keeps
listening. Between `accept()` and command dispatch there is no read of a password, token, key or peer address.

**Shell fallback (CWE-78 / CWE-306).** The child reads up to 0x2000 bytes (0xf6a0) and compares the first four bytes
with the magic words `RTEE WXEE WXDA WXEA WCMD WPUT WGET WXFA` (0xf6b8–0xf75c). A chunk that matches none of them
has its trailing CR/LF stripped and is executed verbatim:

```
0xfb7c: mov  r0, r4            ; the received text
0xfb80: ldr  r1, [pc]          ; "r"
0xfb84: bl   popen             ; /bin/sh -c <text>, uid 0
```

The command's stdout is read from the pipe and `send()`-ed to the client (0xff58–0xffa4), followed by `pclose()`
and the 4-byte terminator `$END` (0xff4c–0xff50 → 0xed9c); the child then reads the next command on the same
connection. `admin` is uid 0 in `/etc/passwd`, so every command runs as root.

![image](image/1.png)

**Built-in `upgrade` (unauthenticated firmware flash).** A framed command `"WCMD" | u32 len | text` selects
built-ins (0xfbcc–0xfcdc): `exit-status`, `load`, `upgrade`, `reboot`, `continue`, `save`; anything else answers
`'<text>' command not implemented.`. For `upgrade` (and `reboot`) the child writes the word into the control pipe
(0xfc38, write end `[r8+4]`), answers `$END` and exits. The listener's select loop treats data on that pipe as a
shutdown request: it closes both sockets, passes the text to the console interpreter 0xeec8 (0x10a34) and
terminates. In that interpreter `upgrade` is `popen("/usr/sbin/fwupdate", "r")` — the vendor updater, which
renames `/tmp/fwupdate.bin` to `/tmp/.fwupdate.bin`, parses it and (for a valid image) flashes it through
`miniroot_init`/`ubiformat` and reboots. The interpreter's own help text documents the behaviour:
`upgrade - run firmware upgrade.` and `<none of above> - run shell command.` (rodata 0x3751c / 0x3754b).

![image](image/2.png)

**Further unauthenticated primitives of the same connection.**
- `WPUT`: `"WPUT" | u32 | name[64] | u32 size | data` → `open(name, O_RDWR|O_CREAT|O_TRUNC, 0600)` and write at an
  arbitrary path (0xfd14–0xfe34). This stages `/tmp/fwupdate.bin` without any shell command.
- `RTEE`: `mmap()` of the flash partition named `Factory` and `memcpy()` of the payload into it (0xf934–0xf9f8).
- `WCMD reboot` → `reboot(0x1234567)` (0xf29c–0xf2a0) through the same pipe hop.
- `WGET` (`"WGET" | u32 | name`, 0xfe3c–0xff04) is meant to return a file, but its `open()` flags argument is never
  initialised (0xfe48); in a trial run it returned only `$END`, so it is not claimed here.

![image](image/3.png)

**Preconditions (attack surface).** `rc.sysinit` only ever runs `factoryd -t` (line 51) and `factoryd -t -d`
(line 66). With `-t` the program execs `/usr/lib/calibration/start` — which starts `factoryd -d` at its line 81 —
when the CALIBRATION flag is set in the WXEE/ART data, the OEM configuration is unreadable from both the `active`
and `backup` banks, or the licence is missing (0x10388–0x104e4); with the hardware-test flag it execs
`/usr/lib/hwtest/start` instead. Otherwise it exits with status 1 unless the ATAS
flag is set (0x104e8–0x104f4). Hence port 7777 is **closed on a correctly provisioned device in normal
operation**, and open in calibration mode (fixed address 192.168.2.66; no packet-filter rules were found in the
firmware's boot scripts) or with ATAS mode on.
The service itself has no authentication in either mode.

## Proof of Concept
Minimal reproduction against a device in calibration/ATAS mode (one TCP write = one command; `-N` makes OpenBSD
netcat half-close after stdin EOF so that the server-side child exits):

```sh
printf 'id\n' | nc -N 192.168.2.66 7777                  # -> uid=0(admin) gid=0(root)  then  $END
printf '/usr/sbin/fwupdate\n' | nc -N 192.168.2.66 7777  # -> runs the vendor updater as root
```

Both lines were run against the emulator in QEMU (`id` and the version query with the host's OpenBSD netcat, see
`poc/emu/nc_transcript.txt`; the updater line with the PoC script below, which sends the same raw text).

`poc/factoryd_7777_poc.py --host <ip> --port 7777` performs the complete sequence on plain TCP connections without
any credential: (1) `id`, firmware version, identity of the parent process; (2) create and read back a marker
file; (3) `WPUT` an invalid image to `/tmp/fwupdate.bin` (md5 printed on both sides) and run `/usr/sbin/fwupdate`
through the shell fallback; (4) stage a second file and send the framed built-in `WCMD upgrade`.
The WPUT frame and the handler logic are documented in the script header; `poc/emu/reproduce.sh <image> <dir>`
re-runs everything in QEMU (about 1 minute; it was repeated once from an empty scratch directory with identical
results). Raw evidence: `poc/emu/poc_transcript.txt`, `poc/emu/console.log`,
`poc/emu/qemu-command.txt`, `poc/emu/run.json`; disassembly helper and listings: `poc/static/`.
The captured transcript is shown in the next section (images 4 and 5).

## Emulation Verification
Level: **full-system QEMU** (QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 384 -accel tcg`,
Debian `vmlinuz-6.1.0-50-armmp`, vendor rootfs packed as a newc initramfs, guest 192.168.2.66,
`hostfwd=tcp:127.0.0.1:59763-192.168.2.66:7777`; full command in `poc/emu/qemu-command.txt`).

```sh
cd <report_dir>
bash poc/emu/reproduce.sh /home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_07/ligowave/LigoBASE_PTMP.MA-1.v7.55-1.47069.img _work/emu
#   = poc/extract_ubi.py (ubi-reader, -k keeps the rwx bits) + poc/emu/runpoc.py (mkinitrd.py, QEMU, PoC client)
```

The vendor `/linuxrc` → `rc.sysinit` → `system_start` chain ran unmodified in guest RAM. Because the emulator has no
configuration/UBI/MTD partitions, the vendor boot printed `* Product default configuration is missing *` /
`* Licence is missing *` and entered calibration mode: `/usr/sbin/factoryd -d` (pid 179, `exe=/usr/sbin/utilbox`,
`Uid: 0 0 0 0`) was listening on `0.0.0.0:7777` and `:::7777` 46 s after QEMU started. Lab changes (RAM only):
the three Lua bytecode entries are wrapped with `#!/bin/sh exec /usr/bin/lua <file>.luac` (the 6.1 kernel has
`binfmt_misc` as an unloaded module, the vendor registers a `luac` handler), the virtio modules are added to
`/etc/rmmod.blacklist`, and the observer assigns 192.168.2.66 to `eth0` (the vendor puts it on `br0`).

Observed, connection 1 (raw-text commands, `WPUT`, shell-triggered updater):

![image](image/4_emulation.png)

Observed, connection 2 (framed built-in `upgrade`) and the guest state dumped on the serial console afterwards:

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| No credential requested before dispatch (0xf570–0xf6b8) | All replies obtained on a plain TCP connection; nothing but commands sent |
| Raw text → `popen()` as root (0xfb7c–0xfb84) | `id` → `uid=0(admin) gid=0(root)`; shell's parent = `factoryd` child (`exe=/usr/sbin/utilbox`, ppid = listener 179) |
| Output streamed back, `$END` terminator (0xff58–0xff50) | Every command answered with its stdout followed by `$END` |
| `WPUT` arbitrary file write (0xfd14–0xfe34) | `/tmp/fwupdate.bin` created, mode `-rw-------` admin/root, md5 equal to the payload sent |
| `fwupdate` takes `/tmp/fwupdate.bin`, checks only the image magic at this stage (0x120a8–0x12170, `Unsupported image format` 0x122c8) | Updater consumed the staged file: renamed to `/tmp/.fwupdate.bin`, answered `fwupdate: Unsupported image format` |
| `WCMD upgrade` → control pipe → interpreter → `popen("/usr/sbin/fwupdate")` → listener exits (0xfc38, 0x10a1c–0x10a78, 0xf2dc–0xf2e4) | `$END`, then EOF; guest shows the second staged file consumed (`/tmp/.fwupdate.bin`, md5 9729c3d5…), listener pid 179 gone, no socket left on 7777 |

Not verified in emulation: the flash write itself (no MTD/UBI device in the emulator, and the PoC deliberately
stages invalid data, so the updater stops at the format check), `WCMD reboot`, `RTEE`, and the boot of a correctly
provisioned device or an ATAS-mode device (the "`-t` exits with 1 unless ATAS" behaviour is from the disassembly).

## Impact
A network-adjacent attacker who reaches a device in calibration/ATAS mode (e.g. an unprovisioned or unlicensed
unit, a device that lost its product configuration, or one left in ATAS mode) gains **unauthenticated remote code
execution as root**: full control of the device and its credentials/keys, the radio and network configuration,
and the ART/`Factory` calibration data (`RTEE`). Because `/usr/sbin/fwupdate` can be triggered the same way and
accepts any well-formed image, the attacker can flash a persistent malicious firmware (kernel + rootfs) and
reboot the device into it; no cryptographic verification exists anywhere on the update path. The built-in
`upgrade`/`reboot` commands and the service shutdown after `upgrade` also give an unauthenticated reboot/DoS.

## Suggested Remediation
1. Do not expose the factory console on production interfaces: bind it only when a manufacturing token is
   physically present, require per-device authentication (mutual TLS or a token stored outside the firmware),
   and never start `factoryd` in field operation (remove the `rc.sysinit` calls and the calibration fallback
   from production builds, or protect calibration mode with a firewall).
2. Remove the shell fallback and the generic file/flash primitives from `factoryd`: replace `popen()`/`system()`
   with a fixed whitelist of operations that take validated, non-string arguments; drop `WPUT`/`WGET`/`RTEE`
   in production builds; also remove the password-less root `getty` and telnetd of calibration mode.
3. Enforce firmware authenticity before flashing: verify an RSA/ECDSA signature (e.g. U-Boot verified boot /
   fitImage with a public key in the boot loader) inside `fwupdate` and in the boot loader, and refuse to
   switch the `active` U-Boot environment variable for unsigned images.

## Verification notes
Re-verified against the firmware image (sha256 matches the queue entry) with a fresh UBI/UBIFS extraction and a
capstone listing of `utilbox`; dynamic confirmation in full-system QEMU as described above. Deviations from the
original analysis (`analysis_batch_07/runs/B07-08/report.md` §5 ISSUE-2 and `verdict.json`):
- Confirmed: `popen(input)` for unknown input (call at 0xfb84), no credential check in the service, `upgrade`
  leads to `/usr/sbin/fwupdate`, and `factoryd` runs as uid 0.
- Correction (exposure): the report states that the listener is bound "in default mode" and that
  `::respawn:/usr/sbin/launchd` starts `factoryd`. `launchd` has no `factoryd` service; the listener is started
  by `/usr/lib/calibration/start:81` (calibration mode) or by `rc.sysinit:66` only when ATAS mode is enabled,
  because `factoryd -t` exits with status 1 otherwise (0x104e8–0x104f4). Port 7777 is therefore not open on a
  provisioned device in normal operation — a precondition that the original report did not mention.
- Correction (code path): the `upgrade` → `popen("/usr/sbin/fwupdate")` code at 0xf2c4–0xf2e4 (the report cites
  0xf2c8/0xf2dc; the call is at 0xf2e4) belongs to the console interpreter 0xeec8, which is reached from TCP via
  the control-pipe hop at 0xfc38 → 0x10a1c–0x10a34; the raw-text `popen()` of the TCP handler is a different
  call site (0xfb84). The conclusion is unchanged and was verified dynamically.
- Correction (detail): the `factorymode 0..3` console command writes WXEE field 0x18 (0xefdc–0xf048 → 0xee6c →
  0x29720); it does not run `/usr/sbin/fw_setenv` (that string at 0x36f55 belongs to the literal pool of the
  preceding error helper). It is also part of the stdin/pipe console interpreter, not of the TCP handler.
- New: fork-per-connection structure, `WPUT` file write, `RTEE` raw flash write, `WCMD reboot`, the listener
  shutdown after `upgrade`, and the `$END` framing.
- The supporting fact for the NO_VERIFY verdict was re-checked: the only `RSA_verify` / `d2i_RSA_PUBKEY_bio`
  call sites are 0x346b4 / 0x3452c (sysconf licence code); the `fwupdate` applet range 0x11f74–0x12f98 contains
  none. The other findings of the original report (CoAP `/fwupgrade`, web `fw_download` command injection,
  companiond distribution) were not re-verified here.

## References
- Firmware URL: https://www.ligowave.com/public/downloads/LigoBASE_PTMP.MA-1.v7.55-1.47069.img
- Firmware ID: B07-08
- Original analyses: `analysis_batch_07/runs/B07-08/report.md`, `state/batch_07_reports/B07-08/verdict.json`
- Earlier emulation pass (boot bring-up only): `emulation_evidence/README_run.md`

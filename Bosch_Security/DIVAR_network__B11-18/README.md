# Bosch DIVAR network — Hard-coded `dahua`/`dahua` account in the network upgrade service (`upgraded`, TCP 3800)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials); contributing: CWE-347 / CWE-494 (no cryptographic verification of the update package) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `DIVAR_network_V3.0.0.R.20190709.bin` (V3.0.0.R, build 2019-07-09; image header platform string `NVR5XXX-4K`) |
| SHA-256 | `4cdd8ae66e5086b749263fa9435f0edb6c9591e72f28a27d73704e1a53e01bf0` |
| Vendor | Bosch Security (B DIVAR network; Dahua NVR 5X-series 4K OEM platform) |
| Firmware ID | B11-18 |
| Report date | 2026-12-28 |

## Summary
The network upgrade daemon of Bosch DIVAR network recorders running firmware V3.0.0.R.20190709 is the BusyBox
applet `upgraded`. It listens on TCP 3800 on all interfaces and its login handler accepts the fixed account
`dahua` / `dahua` that is compiled into the binary, without consulting any account database. An unauthenticated
network attacker who can reach port 3800 can therefore open an upgrade session and push a package of their own:
the device-side update path performs only CRC32 checks and never validates the RSA signature (`sign.img`) that
ships with official packages. The credential check and the complete login/start/data-receive exchange were
reproduced against the vendor daemon running in QEMU (see Emulation Verification).

## Vulnerability Details
**Package and target.** The update file is a ZIP archive whose local-header magic `PK` is replaced by `DH`
(12 members: `Install.lua`, `u-boot.bin.img`, `uImage.img`, `romfs-x.squashfs.img`, slave images, web/custom/logo,
`575S_PMX.bin.img`, `sign.img`). Each `*.img` starts with a 64-byte header (magic `27 05 19 56`, load address at
+0x10, platform name at +0x20 = `NVR5XXX-4K`). The rootfs partition holds the affected binary:
`/bin/upgraded -> busybox` (BusyBox v1.18.4, built 2019-07-09, static ARM EABI5, stripped, 4,047,328 bytes,
SHA-256 `7d1357d7a31bbb8b2d9290ec68ec6421ceed998968ad02e8c05f97502cd2a670`). All addresses below are virtual
addresses of this image (link base `0x8000`; file offset = VA - 0x8000).

**Listener (VA 0x135a10).** `socket(AF_INET, SOCK_STREAM)`, `sockaddr_in {AF_INET, port 0x0ed8 = 3800, INADDR_ANY}`,
`bind()`, `listen(5)` (function called from the applet main at 0x135280). No init script configures a packet
filter (the `iptables` line in `/etc/init.d/S99rcS` is commented out). No init script references `upgraded`
(it is started on demand by the application); in the emulator the lab init started it directly.

![image](image/2.png)

**Login handler (client loop VA 0x135db0, credential check VA 0x136394-0x136428).** A login packet is a 32-byte
header: `[0]` = command (`0x10` or `0xa0`), `[4:8]` = body length, `[8:16]` = user name, `[16:24]` = password.
Both fields are copied out and compared with the constant string `"dahua"` (stored at VA 0x349500, referenced by
the literal pool at VA 0x136d88). Only when both `strcmp()` calls return 0 does execution reach 0x136cf8 ->
0x136794, which prints `UPGRADED_MSG: Login success!` and sends a success reply. Every other account is routed to
a lookup in `/mnt/mtd/Config/passwd`, `/mnt/mtd/Config/Account1` and `/etc/passwd` (0x136428-0x13647c). The
hard-coded pair is never checked against those files, so it cannot be removed or changed by the administrator.

![image](image/1.png)

Reply format (builder VA 0x135b14): for command `0x10` the echo `0x10` with status byte `[8]` = 0 (success) or 1;
for `0xa0` the echo `0xb0` with `[8]` = 0 and `[0xc]` = 5 on success.

**What a successful login unlocks.** The reply path sets the session flag (0x136830) and immediately runs the
"kill Challenge" routine (0x136834-0x136a38): it executes `ps`, and `kill -9`s every process whose line contains
`Challenge` or `sonia`, i.e. the recorder application, before any firmware data has arrived. The session then
accepts a `"start"` package (command `0xc7`, tag `start` at `[0xa]`, total size at `[0x1c]`; the daemon
`malloc()`s that size and acknowledges with `0xba`), followed by data packets, and finally an `End` package
(`Received : %u, FileSize : %u` -> `Download Complete`) which hands the buffer to the installer at 0x137bd8.

**No signature verification on the way to flash.** The installer only checks the per-member magic (`cmp` with
`0x27051956` at 0x137e14), a header CRC32 and a data CRC32, then erases/writes the flash address taken from the
member header (0x137f38-0x137f5c). When the package carries `Install.lua` (as the official one does) the Lua
path is used, which is equally CRC32-only and fails open, and never looks at `sign.img`:

![image](image/5.png)

Neither `sign.img` nor `secboot/public.pem` (RSA-2048 public key, `/usr/bin/secboot/public.pem`) is referenced
by any string in `busybox`, `dsh` or `init`, so the signature that Bosch ships is never verified on the device.
An attacker-built package therefore passes the same checks as an official one.

## Proof of Concept
`poc/poc_3800_login.py` implements the three packets (login, `start`, data). It is the harmless variant: it stops
before the `End` package, so nothing is installed or flashed.

```sh
python3 -I poc/poc_3800_login.py <device-ip> 3800            # defaults: --user dahua --password dahua --cmd 10
python3 -I poc/poc_3800_login.py <device-ip> 3800 --user admin --password admin   # control: refused
```
Observed in the emulator for the first command: `[1] login ... -> SUCCESS reply=10 00..00`, `[2] "start" -> ACK
reply=ba .. 73 74 61 72 74 .. 01`, `[3] sent 64 data bytes`. With other credentials step 1 returns status byte 1
and the daemon logs `Password error` / `Account not exist!`; a data packet on such a connection is rejected with
`Please login first`. To actually reflash a device an attacker appends the remaining data packets and the `End`
package; the 64-byte filler used here is dropped at that point (`Can't Find The "End" Package`).

## Emulation Verification
**Level 1 - full-system QEMU (confirmed for login + start + data-receive).** Driver: `poc/emu_upgraded_login.py`.
The rootfs partition is booted as an initramfs with `qemu-system-arm -M virt` (Debian `vmlinuz-6.1.0-50-armmp`, TCG,
`restrict=on`, one forward `127.0.0.1:<port> -> 192.168.1.101:3800`); a lab init brings up `eth0` and starts the
vendor `/bin/upgraded`. `netstat -lnt` in the guest shows `0.0.0.0:3800 LISTEN` (`/proc/net/tcp`: `00000000:0ED8 ... 0A`).

![image](image/3_emulation.png)

| Step | Sent | Daemon reply / console |
|---|---|---|
| test1 | login `root`/`wrongps1`, then `start`, then 64 data bytes | status 1, `Password error`; `start` ack `0xba`; data -> `Please login first` |
| test2 | login `dahua`/`wrongps1` | status 1, `Account not exist!` |
| test3 | login `dahua`/`dahua` (`0x10`), `start`, 64 data bytes | status 0, `Login success!`, `Can't find any challenge pid`; `Received : 64, FileSize : 64` |
| test4 | login `dahua`/`dahua` (`0xa0`) | `0xb0`, status 0, sub 5, `Login success!` |
| test5 | login, then alive package `0xa1` | `Receive A1(alive package)`, reply `0xb1` |
| test6 | no login, `start`, 64 data bytes | `start` ack `0xba`; data -> `Please login first` |

Side observation (test1/test6): the `start` package is acknowledged before any successful login, so an
unauthenticated client can make the daemon allocate a buffer of an attacker-chosen size; data transfer is refused.

**Hardware shim (disclosed).** The unmodified daemon exits during start-up because the Hi3536 kernel drivers do
not exist in QEMU: with the pristine binary the guest console shows `[LIBRES] ERROR (ResInit|448): resource init
faild,exit the process`, no listener appears (`--no-shim` control run: `listener NOT UP after 21 s`). For the PoC
run only, two hardware-initialisation functions of the scratch copy were replaced by `mov r0,#0; bx lr`
(VA 0x0a7d50 `ResInit`, VA 0x088d9c `InitDvrSystem`; 8 bytes each). The authentication, protocol, socket and
installer code is byte-identical to the firmware image. With the shim the daemon still logs the missing drivers
(`WatchdogCreate failed`, `reset_watchdog`), which does not affect the protocol handling.

**Level 2 - function-level emulation of the pristine binary (confirmed).** `poc/emu_login_check.py` maps the
unmodified `busybox` into Unicorn and executes the vendor machine code from 0x136394 with a login packet in the
receive buffer. The vendor's own `strcmp` code returns 0/0 for `dahua`/`dahua` and the run reaches
`UPGRADED_MSG: Login success!`; any other pair takes the password-file branch and ends in `Operate file failed`
(reply result -3 when no password file can be opened).

![image](image/4_emulation.png)

**Earlier harness result (`emulation_evidence/`).** `emu_boot_probe.py` reports `NoWebDaemon` for the bare rootfs
(exit 1) and boots with the vendor init (`/init`, `/sbin/init`) reach the `dsh` shell only: the main application
`/var/Challenge` aborts at `open /dev/dh_resource failed` (exit 139) and no TCP/UDP socket is ever opened. That is
why the web-UI upgrade path could not be exercised and the daemon was started directly instead. Raw logs of the
PoC run above (`qemu.cmd`, `shim.txt`, `transcript.txt`, `console.log`, `guest_evidence.txt`, Unicorn trace and
the `--no-shim` control) are kept in `emulation_evidence/fullsystem_poc/`.

**Not verified.** The `End` package, the installer and the flash write were not executed (no MTD in the emulator,
and no device was available); the PoC ends one packet earlier. The web front-end path, the set of sales models
that share this package, and the reachability of port 3800 on a customer network were not tested.

## Impact
An attacker with network access to TCP 3800 needs no user account: the credential is the same on every device
running this firmware and is printed in the binary. A successful login already stops the recorder application
(`kill -9` of `Challenge`/`sonia`, i.e. loss of recording), and the session then accepts an arbitrary package
which - absent any signature check - is written to flash and activated by the reboot that the daemon triggers.
This yields persistent, boot-level control of the recorder (C:H/I:H/A:H). `PR:N` is used because the
hard-coded credential is public, not a privilege granted to the attacker. The flash write itself was not executed
in the emulator (see "Not verified"), so the final step rests on the static analysis of the installer.

## Suggested Remediation
1. Remove the `dahua`/`dahua` special case from `upgraded`; authenticate upgrade sessions only against the
   device's account database (or a session token issued by the regular login), and rate-limit/lock out attempts.
2. Verify the package signature (`sign.img` against a pinned vendor key, e.g. `/usr/bin/secboot/public.pem`)
   before any flash write on both the C and the `Install.lua` path, and remove the fail-open `return 1` branches.
3. Bind the upgrade service to interfaces where it is needed, require an authenticated session before handling
   `start`, and do not stop the application until a verified package has been received.

## References
- Firmware URL: https://downloadstore.boschsecurity.com/FILES/DIVAR_network_V3.0.0.R.20190709.bin
- Firmware ID: B11-18
- Files: `poc/poc_3800_login.py` (PoC), `poc/emu_upgraded_login.py` (full-system driver), `poc/emu_login_check.py`
  (Unicorn), `poc/disasm.py` (annotated disassembly used for verification), `poc/make_shots.py`, `emulation_evidence/`.

## Verification notes
- Re-derived from the firmware file (SHA-256 re-computed): package layout, 64-byte image header, the login code
  at 0x136394-0x136428, the listener at 0x135a10, the reply builder, the `start`/`End` handling and the
  installer magic compare at 0x137e14. `Install.lua` lines 158-176 and 275 match the original analysis.
- The original report gives addresses without stating their base: they are virtual addresses (file offset = VA -
  0x8000), e.g. the string `"dahua"` is at file offset 0x341500 / VA 0x349500.
- Correction: the `kill -9` of `dvrhelper`/`Challenge`/`sonia` runs right after a successful login reply, before
  any firmware data arrives (the original report places it after package reception); observed in the emulator.
- Clarification: the exact sales model ("DIVAR network 5000" in the original report) could not be confirmed from
  the image; only the platform string `NVR5XXX-4K` and the package name are evidenced. `/usr/bin/secboot/public.pem`
  is 451 bytes (RSA-2048 public key), not 2046 bytes as stated there.
- New observation: the `start` package is acknowledged without a successful login (dynamic, test1/test6).

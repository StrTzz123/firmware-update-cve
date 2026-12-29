# NETGEAR ProSAFE FVS336Gv3 — Firmware upgrade erases and writes /dev/mtd2 without signature or integrity verification

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (web upload with an administrator account); 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (TFTP path, see below) |
| Affected firmware | `fvs336gv3_v4.3.3-6.zip` (FVS336Gv3 4.3.3-6, 2015) |
| SHA-256 | `529fb53ea126274d47c3af90eb7a7f6a7eb38907675f3fd69344cfb8bda2699b` (zip); inner `fvs336gv3_v4.3.3-6.img` `17ef9066b38b61621fcda4e4f8fe1d9a5371794568f78f5ce9cf53fd60b50044` |
| Vendor | NETGEAR |
| Firmware ID | B13-08 |
| Report date | 2026-12-28 |

## Summary

The firmware update function of the NETGEAR ProSAFE FVS336Gv3 VPN firewall (firmware 4.3.3-6)
copies an uploaded image to the boot partition `/dev/mtd2` without checking a signature, a
checksum, a magic value, a version or the product id. The web handler passes the freshly
uploaded file straight to `firmware.upgrade()`, whose C back-end runs `/pfrm2.0/bin/upgrade`,
which in turn runs `upgradeCustom.sh` and `flashappimage`; the last one skips the 64-byte
header and writes every remaining byte to flash. The only validation routine in the product
(`firmImageVerify`, a keyless byte-sum check) is dead code. An attacker who can supply an image
to the updater — through the admin web UI (default password `admin`/`password`) or by answering
the unauthenticated TFTP fetch of the CLI upgrade — can overwrite the `/dev/mtd2` flash partition without cryptographic or checksum validation. In full-system QEMU emulation, the unmodified vendor upgrade chain erased `/dev/mtd2` and wrote a 1,167,960-byte unverified test payload identically after skipping the 64-byte header (`reboot` was shimmed and post-reboot CramFS boot/bank switching was not exercised).

## Vulnerability Details

All paths are inside the app partition (big-endian CramFS at offset 0x40 of the `.img`, mounted
as `/pfrm2.0`; MIPS64r2 Octeon, N32 ABI).

**1. Web handler — no content check.** `pfrm2.0/var/www/settings_backup.htm`, form `imageUpload`
(line 304, `enctype="multipart/form-data"`, file input `txtUploadFile`, submit button
`button.upgrade.settings_backup`). The multipart parser `share/lua/5.1/cgilua/post.lua` stores the
file as `/tmp/upload/<TeamF1Login cookie>`; lines 12-31 then call `firmware.upgrade()` on it.
Nothing is inspected in between: neither the `NS01LTPA` magic nor the length field of the
64-byte header, no checksum, no signature. The page does contain a checksum test — but only for
the *settings restore* branch (`config.verifyChecksum`, line 46).

![image](image/1.png)

**2. Lua wrapper and C back-end.** `share/lua/5.1/teamf1lualib/firmware.lua` (Lua 5.1 bytecode):
`upgrade(filename)` only tests the global `ACCESS_LEVEL` (0 = administrator, otherwise it returns
`ACCESS_DENIED`, `ADMIN_REQD`) and then calls `firmwareLib.callFirmwareUpgrade(filename)`; the
module contains no checksum/hash/signature string at all. `lib/firmwareLib.so`,
`callFirmwareUpgrade` at 0xc50 (248 bytes): `lua_tolstring`, `adpCmdExec("/pfrm2.0/bin/upgradeCopy.sh")`
(rodata 0xf78), `strlen`/`strcat` with `"/pfrm2.0/bin/upgrade "` (0xf98) and `" "` (0xfb0), then a
second `adpCmdExec`.

**3. `pfrm2.0/bin/upgrade`, `main()` at 0x10000c20.** The complete call list is
`strlen`, `memset`, `strcpy`, `adpCmdExec`, `snprintf`, `adpCmdExec`, `printf`, `exit`. The only
test on the file name is `strlen(argv[1]) < 0x40`; no verification function is reached:

![image](image/3.png)

**4. Flashing.** `upgradeCopy.sh` copies the tools to `/mnt/tmpfs` (a symlink to `/tmp`);
`upgradePrep.sh` kills the daemons; `upgradeCustom.sh:3-23` runs `flashappimage $1`, flips the
boot flag and schedules `reboot -d 10`. `flashappimage` erases the whole app partition and writes
the file from byte 64 on, discarding the header, with errors redirected to `/dev/null` and an
unconditional `exit 0`:

![image](image/2.png)

**5. The only check in the product is dead code.** `bin/upgrade` exports `firmImageVerify`
(0x100011a8, 1444 bytes; rodata strings "invalid reserved value / magic1 / magic2 / firmware
length / CRC / priority / device name" at 0x10001ea0-0x10001f20), plus `firmCheck` (0x10001750)
and `firmUp` (0x10001870), which are the only callers of each other. `main()` never calls them,
no `jal`/`bal` in `.text` targets them and no other module imports them (`bin/firmUpdtVer` only
carries its own copy). Its checksum is a keyless byte sum, and its expected header (reserved word
must be 0) does not even match NETGEAR's own images, which start with `NS01LTPA`.

**6. CLI path over unauthenticated TFTP.** `etc/clish/utilities.xml:102-111` defines
`util firmware_upgrade <filename> <serverIpAddress>` (`access="admin"`); `teamf1lualib/utilitiesCLI.lua`
(bytecode) runs `/usr/bin/tftp -g -l /var/image/<fn> -r <fn> <ip>` followed by
`/pfrm2.0/bin/upgradeCopy.sh` and `/pfrm2.0/bin/upgradeCustom.sh /var/image/<fn>`. The client
exists: `/usr/bin/tftp -> /bin/busybox` (BusyBox 1.17.4, `CONFIG_FEATURE_TFTP_GET=y`) in the
base rootfs that is embedded in the kernel inside this image. TFTP has no authentication, so a
host that answers the request chooses the image.

**7. No rollback protection.** The image is not compared with the running version, so an older
release can be re-flashed (downgrade).

## Proof of Concept

Scripts are in `poc/`; the lab is in `poc/emu/`.

1. Build a forged image: a 64-byte header (any content, here `NS01LTPA.9.9.9-POC-…` plus zero
   padding) followed by arbitrary data. In the lab: 24 marker lines
   `PWNED-FVS336Gv3-UNSIGNED-IMAGE-…` and a copy of the vendor BusyBox (1,168,024 bytes total).
2. *Web path (what the browser sends, `poc/emu/poc_unverified_upgrade.sh`)*: log in with
   `POST /scgi-bin/platform.cgi` (`USERDBUsers.UserName=admin`,
   `USERDBUsers.Password=password`, `button.login.USERDBUsers.router_status=Login`), then
   `POST /scgi-bin/platform.cgi` multipart with `thispage=settings_backup.htm`,
   `button.upgrade.settings_backup=Upgrade` and the file part `txtUploadFile`. The device
   answers with the countdown page and reboots into the uploaded image.
3. *Executed in the emulator (`poc/emu/poc_firmware_upgrade.sh`)*: place the file in
   `/tmp/upload/` and call the vendor `firmware.upgrade()` with the vendor interpreter, once
   without and once with an administrator session (`ACCESS_LEVEL=0`).

An image carrying the marker text ends up at offset 0 of `/dev/mtd2` (see the next section).

## Emulation Verification

**Level: full-system QEMU** (MIPS64 big-endian, Octeon N32 userland). The Codex boot recipe in
`emulation_evidence/` was reused and extended: QEMU 10.2.1 `mips64-softmmu` patched to execute
Octeon instructions and to mirror the legacy `$26` thread pointer, Debian kernel
`vmlinux-4.19.0-21-5kc-malta`, guest initramfs = vendor base rootfs (BusyBox init, `/sbin/rc`)
plus the CramFS app partition at `/pfrm2.0`. The vendor boot completes to `/sbin/rc complete`
and `FVS336GV3 login:`; the vendor `httpd` listens on 80/443 and serves the NETGEAR login page
(`emulation_evidence/README_run.md`, `console.log`, `probes.txt`, `guest-page.raw`).

![image](image/5_emulation.png)

Two lab-only additions were needed because Malta has no flash: a RAM "flash" (tmpfs files →
loop devices → `block2mtd`, `/dev/mtd0-4`, mtd2 = 32 MiB) so the unmodified vendor `mtd_debug`
really erases and writes, and a logging `/sbin/reboot` stub. Nothing of the update chain was
changed. Commands: `poc/emu/build_qemu.sh`, `prepare_rootfs.py`, `pack_guest.py`, `vm.py`
(argv in `emulation_evidence/rerun_upgrade/argv.txt`), then the PoC.

![image](image/4_emulation.png)

| Static claim | Observed in the emulated device |
|---|---|
| `firmware.upgrade()` requires an administrator | without session: `ACCESS_DENIED ADMIN_REQD`, nothing executed |
| `upgradeCopy.sh` stages the tools in `/mnt/tmpfs` | `upgrade upgrade.sh upgradePrep.sh upgradeCustom.sh flashappimage eraseall` present afterwards |
| `flashappimage` erases `/dev/mtd2` (0x1d20000 bytes) | `Erased 30539776 bytes from address 0x00000000 in flash` |
| no check before writing | function returned `0` after 7 s for an image without any valid header |
| `reboot -d 10` activates the new bank | reboot stub logged `76 /sbin/reboot -d 10` |
| bytes after the 64-byte header are written unchanged | md5 of `/dev/mtd2[0:1167960]` = md5 of the forged payload = `4be6adc062db561d0ee0a509979c1089`; the partition starts with the `PWNED-…` lines |

Raw output: `emulation_evidence/rerun_upgrade/` (`transcript.txt`, `lab_channel.log`,
`console.log`, `README_rerun.md`).

Not verified in emulation: the HTTP front-end. The HTTPS login was accepted (`Login Successful
for geardomain user admin(Admin)` in the guest syslog), but the vendor CGI then crashes in
`lib…-umi.so` because the board has no Octeon UMI hardware, so no session cookie is returned and
the multipart upload could not be sent (`web_frontend_attempt_run4.txt`). The PoC therefore starts
at `settings_backup.htm:20`, the call the page itself makes. Also not covered: the vendor
bootloader is not part of this image, so a boot-time check of the new bank is unknown; the TFTP
path was verified statically only.

## Impact

Whoever can hand a file to the updater controls the appliance permanently: the app partition
holds the web server, the CLI, the firewall, VPN and routing daemons, all run as root after the
automatic reboot. This gives persistent root-level code execution on a security gateway, with the
usual consequences (traffic interception, credential capture, a foothold behind the firewall) and
the possibility to re-flash an old, vulnerable release. Preconditions: an administrator account
for the web form — the factory default is `admin`/`password` (`etc/teamf1.cfg.defaults.ascii:229-230`)
— or the ability to answer the TFTP fetch while an administrator runs the CLI upgrade.

## Suggested Remediation

1. Sign firmware images (e.g. RSA-3072/ECDSA P-256 over a digest of the image) and verify the
   signature with a public key stored in the boot loader before anything is written to flash;
   have `bin/upgrade` fail closed when verification is impossible.
2. Replace the TFTP fetch by an authenticated, integrity-protected download, and add anti-rollback
   (reject images older than the running version).
3. Treat erase/write errors as fatal (no `> /dev/null`, no unconditional `exit 0`) and force a
   password change away from the default at first login.

## References

- Firmware URL: https://www.downloads.netgear.com/files/GDC/FVS336GV3/fvs336gv3_v4.3.3-6.zip
- Firmware ID: B13-08

## Verification notes

Everything above was re-derived from the firmware file on the server (read-only; unpacked with a
small Python CramFS/initramfs extractor, `poc/emu/prepare_rootfs.py`; disassembly with capstone,
`poc/disasm_verify.py`, listing in `poc/upgrade_main_disasm.txt`). Differences from the earlier
analysis report:

- **Line numbers corrected.** In `flashappimage` the `dd` is line 23 and the `mtd_debug write`
  calls are lines 26/28 (report: "14-16"); in the legacy `upgrade.sh` the md5sum lines are 18-20
  and the `dd` lines 23/26 (report: "12-14"). The web handler block is lines 12-31.
- **`bin/upgrade` addresses.** The calls are at 0x10000c98, 0x10000cbc and 0x10000cd0; the
  values in the report (0x10000c94/0xcb0/0xcc8) are the preceding GOT loads. `exit(0)` at
  0x10000ce0 belongs to the *failure* path of `upgradePrep.sh`; the normal path ends with
  `printf("Usage: %s <firmware file> ")` and `exit(-1)` (vendor quirk, not security relevant).
- **The image does contain the kernel and the base rootfs.** A gzip'd vendor kernel
  (`Linux version 2.6.21.7-Cavium-Octeon`, built 2015-06-24) sits at CramFS offset 0x4c and
  carries a built-in initramfs (gzip at vmlinux+0x47c000) with BusyBox, `/sbin/rc`,
  `/bin/getmd`, `/usr/bin/tftp`. This closes the open point "/usr/bin/tftp existence" of the
  report: the client is present.
- **New observations.** `firmware.upgrade()` has a second `ACCESS_LEVEL` gate (seen in
  emulation); the settings-restore branch of the same page does call a checksum routine while the
  firmware branch does not; `sbin/rc`, `etc/userInit` and `etc/platformInit` contain no boot-time
  verification of the app partition (`firmUpdtVer` only records a checksum).
- **Unchanged conclusions.** No signature/integrity check in the live update path (confirmed
  dynamically); `firmImageVerify` is dead code; default credentials `admin`/`password` are also
  present in the database created at boot in emulation.

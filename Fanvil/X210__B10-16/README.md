# Fanvil X210 — Unauthenticated firmware-upgrade CGI in service mode and a CRC32-only update chain: an attacker-built image is accepted and flashed

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature; CWE-306 Missing Authentication for Critical Function |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `x210-6924-P0.18.21-2.0.5-3305T2020-05-09-20.10.28.z` (2.0.5 / P0.18.21, Broadcom BCM911188, ARMv7 soft-float, Linux 3.4.74) |
| SHA-256 | `daf5ace4d2f1b799e10caae06d4df3953bba2c1106c7adfee5c4f345891430e7` |
| Vendor | Fanvil |
| Firmware ID | B10-16 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The Fanvil X210 firmware update chain performs no cryptographic signature verification, relying solely on
public magic values, a plain-text product ID, and self-consistent CRC32 checksums. Combined with an
unauthenticated firmware-upgrade CGI exposed on TCP 8080 during service mode, an adjacent unauthenticated
attacker can flash a forged image to the inactive A/B bank. Full-system emulation with the unmodified vendor
binaries confirmed the forged image is written to flash and reported as a successful upgrade.

- **Affected Product & Firmware**: Fanvil X210 (`2.0.5` / `P0.18.21`, firmware `x210-6924-P0.18.21-2.0.5-3305T2020-05-09-20.10.28.z`, SHA-256 `daf5ace4d2f1b799e10caae06d4df3953bba2c1106c7adfee5c4f345891430e7`).
- **Vulnerability Type & CWE**: CWE-347 (Improper Verification of Cryptographic Signature); CWE-306 (Missing Authentication for Critical Function). CVSS 3.1: 7.5 (`CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `lib/libota.so` (`ota_isValidTypeHdr_fanvil` 0x51a0, `ota_ProgramApp` 0x4d10, `ota_isValidAppCrcs` 0x3d90) and `webroot/cgi-bin/ota-upgrade-cgi` on busybox httpd TCP 8080.
- **Attack Vector & Preconditions**: Adjacent network attacker (AV:A) with no credentials while the phone is booted into its key-triggered service mode (`postdetect = 1`); `AC:H` reflects this precondition.
- **Confirmed Impact**: Unauthenticated flashing of an attacker-built kernel/rootfs to the inactive A/B bank with persistence as root on reboot, or device bricking via boot partition overwrite.

## Summary

The Fanvil X210 firmware update chain never verifies a signature. `lib/libota.so` accepts an
update image that carries a public magic (`0x7d9f8001`), a plain-text product ID (`6924`, compared
with `/etc/product`) and self-consistent CRC32 values; the library imports no crypto code at all.
In addition, the upgrade CGI `/cgi-bin/ota-upgrade-cgi` (busybox httpd, TCP 8080) is not covered by the
only access rule in `etc/httpd.conf` and performs no credential check of its own. While the phone is in
its key-triggered service mode, any device on the same network can therefore POST an attacker-built
image that is written to the inactive kernel/rootfs partitions and activated by the A/B control block
(`ota_switchSides`). This was reproduced end to end in QEMU with the unmodified vendor binaries: the
forged image was flashed and the vendor updater reported `Software Upgrade Successful`.

## Vulnerability Details

**Platform.** `.z` = 0x60-byte packet header (magic `+<_>)<(>*<&>^<%>`, a 16-byte "digest" used only for
duplicate detection, PID at 0x3C),
OTA TypeHdr at 0x60 (`magic, version, crc32`, big-endian), AppHdr at 0x6C (0x94 bytes: `kcrc, ksize, fcrc, fsize`,
date, name `ota_BCM911188SV_x6_v6_5_.bin`, header CRC32), kernel zImage at 0x100, UBI/UBIFS rootfs at 0x294310.

**1. No cryptographic verification (all update paths).** `readelf -d lib/libota.so` lists only `libc.so.6`;
the undefined symbols contain no `RSA*`, `SHA*`, `MD5*` or `EVP_*`. `ota_isValidTypeHdr_fanvil` (0x51a0) checks
the PID with `memcmp(pkt+0x3c, first 4 bytes of /etc/product, 4)`, then magic, CRC32 of the first 8 header bytes
and `version <= 1`. `ota_ProgramApp` (0x4d10) checks `ota_CrcAppHdr` (CRC32 over 0x90 bytes), `ota_isValidAppCrcs`
(0x3d90) compares `kcrc`/`fcrc` with the CRC32 of the data it just wrote with `pwrite`. `ota_ProgramBoot` (0x4b1c)
does the same for the boot1/boot2 partitions. Header CRCs are computed over the `ntohl`-converted headers
(TypeHdr: first 8 bytes; AppHdr: 0x90 bytes); the vendor sample values match (0x33134a12 / 0xad3d6d35), so even
the genuine image carries nothing but CRC32. The TypeHdr `version` field selects the app path (`0`: kernel and
rootfs via `ota_ProgramApp`) or the bootstrap path (`1`: boot1/boot2 via `ota_ProgramBoot`), and the target bank
is selected from `ubi.mtd=` in `/proc/cmdline` (`ota_getbank`).

![image](image/1.png)

**2. Unauthenticated CGI.** `etc/httpd.conf` has two lines, `*.php:/bin/php` and `/html:root:*winline`: only the
`/html` prefix needs Basic auth. `webroot/cgi-bin/ota-upgrade-cgi` reads only `CONTENT_LENGTH`, `REQUEST_METHOD`,
`QUERY_STRING`, `REMOTE_ADDR`, dispatches for `page=upgrade|upgrade_and_reboot`, POST and `action=submit`, and goes
straight to the flasher. For `page=upgrade` the TypeHdr is read at offset 0 of the uploaded part (the inner file
`.z[0x60:]`, no PID check); with `name=not_match` (added by `upgrade.html` when the file name does not match) the
packet header is read and the PID compared. A wrong PID yields `Software Upgrade Failed -PID not match (57575757)...`.

![image](image/2.png)

**Precondition.** The busybox httpd is started by `etc/init.d/onephone_apps:286-288` only in the branch
`postdetect = 1`, which `etc/init.d/udev:14-28` sets when a key is pressed within 3 seconds after power-on
("Press pond key in 3 seconds to stop the fanvil wdog"). In that service mode `post -p x210` and httpd run instead
of XGUI. In normal operation XGUI runs; it contains HTTP-authentication code and no reference to `/cgi-bin`
or `/webroot` (strings), so exposure of this CGI in normal mode was not established.

![image](image/3.png)

**Other entry points into the same flasher.** `sbin/fwupg.sh:73-74` copies user-supplied kernel/rootfs files with a
raw `dd` into the backup partitions (verified in the file). Static analysis also indicates that
XGUI `packetHeaderCheck` (0x28a82c) accepts provisioning/OTA packages by magic + PID + a self-declared digest and runs
`SHELL`/`Pre.sh`/`Post.sh` entries as root. No version or anti-rollback comparison exists in `libota.so` (symbol and
string review: the only version field checked is the TypeHdr format version).

## Proof of Concept

`poc/forge_image.py` needs neither a key nor a vendor tool. It replaces the single UBIFS data node of the boot script
`/etc/init.d/local` (run by `/etc/init.d/rcS` as root, `S099local`) with a 74-byte script that prints
`[B10-16 PoC] attacker script runs as uid=$(id -u)`, keeps the node length, recomputes the UBIFS node CRC, the
`fcrc`, the AppHdr CRC and the header CRCs, and stores a fresh value in the digest field (not read on this path).

```sh
python3 -I poc/unpack.py x210-6924-...-20.10.28.z _work          # ubi-reader, keeps exec bits
python3 -I poc/forge_image.py x210-6924-...-20.10.28.z forged.z   # sha256 e6f5969d...b6b55, 523 bytes differ
# on the phone (service mode), no credentials:
curl -isS -X POST -F 'file=@forged-inner.bin' \
  'http://<phone>:8080/cgi-bin/ota-upgrade-cgi?page=upgrade&action=submit'      # forged-inner.bin = forged.z[0x60:]
# or the complete packet:  ...?page=upgrade&action=submit&name=not_match  with file=@forged.z
# page=upgrade_and_reboot reboots into the new bank afterwards (vendor form option)
```

The forged image re-extracts with ubi-reader; the only file that differs from the vendor rootfs is
`etc/init.d/local` (`poc/emu/evidence/forge_image.log`).

## Impact

An attacker on the phone's network can replace kernel and rootfs of the inactive bank with arbitrary content while
the phone is in service mode, without credentials: the attacker's script runs as root on the next boot (persistent
code execution, interception of calls and credentials, brick by writing `boot1`/`boot2` through the same CGI). Every
other update path (provisioning URL, CLI, USB) inherits the missing signature check, so an on-path attacker or a
default-credential administrator can do the same in normal operation; downgrades are not prevented.

## Suggested Remediation

1. Verify an ECDSA/RSA signature over TypeHdr + AppHdr + payloads with a public key stored outside the updatable
   partitions, in `libota.so` before any erase, and reject unsigned images on every path (web, provisioning, USB, CLI).
2. Require an authenticated session for `/cgi-bin/ota-upgrade-cgi` (or remove it from service mode) and bind the
   service-mode httpd to a restricted interface; check the PID from the image instead of trusting `name=not_match`.
3. Add an anti-rollback counter to the A/B control block and remove `sbin/fwupg.sh` raw `dd` and the `SHELL` entries.

## Emulation Verification

**Level: full system** (`qemu-system-arm` 10.2.1, `-M virt,highmem=off -cpu cortex-a15 -m 512M`, Debian
`vmlinuz-6.1.0-50-armmp`, the firmware rootfs (686 files) as initramfs, vendor `/sbin/init` and `/etc/init.d/rcS`,
ports forwarded to 127.0.0.1 only). Baseline checks confirmed vendor httpd on :8080 was reachable and `/html/*`
returned 401. Raw outputs of the run shown are in `poc/emu/evidence/run8_*`, and `clean_rerun_*` holds a second
run of the documented steps from an empty scratch directory with identical results.

Environment setup, none of which modifies `httpd`, `ota-upgrade-cgi`, `lib/libota.so` or `mtd-utils`: generic
ARM kernel; `tmpfs` mounted for the data partitions; `/var/run/postdetect` set to 1 so the vendor init script
takes the service-mode branch; and, for stage 2, a file-backed NAND device model (`/dev/mtd0..7`) with
`LD_PRELOAD=/lab/mtdfake.so` in the guest implementing `ioctl(MEMGETINFO/MEMERASE/MEMREADOOB/MEMGETBADBLOCK)`
(`poc/emu/mtdfake.c`), plus a synthesized partition table (`poc/emu/mkptable.py`: k0/k1 4 MiB, root0/root1 40 MiB,
ctrl 2 MiB).

```sh
python3 -I poc/emu/vm_poc.py --rootfs <extracted rootfs> --devices _work/devices.json \
  --modules ~/datasets/kernels/arm_virt/modules --vendor-z <vendor.z> --forged-z forged.z \
  --out _work/run8 --stage 2 --lab-extra flash.sh=/lab/flash.sh --lab-extra verify.sh=/lab/verify.sh \
  --lab-extra mtdfake.so=/lab/mtdfake.so --lab-extra parttable.bin=/lab/parttable.bin \
  --lab-extra forged-root.bin=/lab/forged-root.bin        # one VM per run, ~113 s, closed by the driver
```

Stage 1, stock vendor boot (httpd started by the vendor init script, PID 353 as root):

![image](image/4_emulation.png)

Stage 2, same VM after `flash.sh`: the unauthenticated POST of the forged image is processed by the vendor CGI
and libota all the way through the flash write and the control-block switch:

![image](image/5_emulation.png)

| Static claim | Observed in QEMU |
|---|---|
| `/html` is protected, `/cgi-bin` is not | `GET /html/upgrade.html` = 401 + `WWW-Authenticate: Basic`; the CGI answers 200 and executes |
| PID is a plain-text `memcmp` | forged packet with PID `9999`: `PID not match (57575757)` |
| Only magic/CRC32 are checked | vendor and forged images reach the same point (`cannot read partition table` without flash) |
| Forged image is flashed | with the NAND device model: `flash_eraseall` on `/dev/mtd3`, `/dev/mtd5`, `Software Upgrade Successful. Please Reboot to Activate...` |
| Attacker content lands in flash | k1 = uploaded kernel (identical MD-5); root1 differs from the uploaded rootfs in 1477 bytes, all inside UBI erase-counter headers; `grep -c 'B10-16 PoC' /dev/mtd5` = 1 |

## References

- Firmware URL: https://download.fanvil.com/Firmware/Release/X210/2020-05-12/x210-6924-P0.18.21-2.0.5-3305T2020-05-09-20.10.28.z
- Firmware ID: B10-16
- PoC and evidence: `poc/` (`forge_image.py`, `unpack.py`, `annot_cgi.py`, `emu/`), `poc/emu/evidence/`, `emulation_evidence/`

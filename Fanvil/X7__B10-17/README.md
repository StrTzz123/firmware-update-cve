# Fanvil X7 — Recovery-mode web server on TCP 8080 flashes firmware without authentication; images are never signed (CRC-32 only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` — `AV:A` for the fixed `192.168.1.179/24` recovery subnet (`8.1` with `AV:N` if routed), `AC:H` because the phone must be in recovery mode |
| Affected firmware | `x7-6926-P0.18.21-2.0.5-3845T2020-05-09-20.38.45.z` (X7, version P0.18.21-2.0.5, built 2020-05-09; Broadcom BCM911188SV "x6", Wind River Linux 3.4.74, 32-bit little-endian ARM, glibc) |
| SHA-256 | `74c85293024727e5b86b06f618dc5810df863a0b7ee37631b5c257bcb9deb22e` |
| Vendor | Fanvil |
| Firmware ID | B10-17 |
| Report date | 2026-12-29 |

## Summary
When a Fanvil X7 boots into its recovery ("POST") mode it runs only a BusyBox `httpd` on TCP 8080
(`httpd -h /webroot -p 8080`). Its configuration protects the HTML pages under `/html` but nothing under
`/cgi-bin`, so any host that can reach the phone can POST a firmware image to
`/cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit` — without a login, cookie or token — and the
CGI hands the bytes straight to `libota.so`, which programs kernel and rootfs into flash and reboots.
Nothing in this chain verifies a signature: the image is "authenticated" by a 4-byte ASCII product id that
the CGI compares only when the client asks for it, and by plain CRC-32 values that the forging script
recomputes.
An attacker with a phone in recovery mode (3-second key press at power-on, e.g. during installation or
troubleshooting) therefore installs arbitrary firmware with full control of the device. The same unsigned
format is accepted by every other update path of the normal mode (static evidence).

## Vulnerability Details
**1. Unauthenticated recovery-mode web server.** `etc/rc.d/S009udev` → `etc/init.d/udev:14-28,128` sets
`/var/run/postdetect=1` when `getFirstEvent /dev/input/event0` reports a key pressed during the first
3 seconds. `etc/init.d/onephone_apps:279-288` then starts `post -p x7 &` and `httpd -h /webroot -p 8080 &`
instead of the GUI (`XGUI`), on the fixed address `192.168.1.179` (`etc/init.d/network:40-41`). BusyBox
httpd reads `/etc/httpd.conf`, whose only access rule is `/html:root:*winline` (a hard-coded vendor
credential for the pages); `/cgi-bin/*` has no rule, so requests to the CGI are served to everyone.
![image](image/1.png)

**2. The CGI performs no authentication.** `webroot/cgi-bin/ota-upgrade-cgi` (8,028 bytes, ARM, base 0x8000)
imports no credential or session API. `main()` at `0x91c8` reads exactly four environment variables
(`CONTENT_LENGTH`, `REQUEST_METHOD`, `QUERY_STRING`, `REMOTE_ADDR`, `0x9204-0x922c`), requires
`REQUEST_METHOD=POST` and `action=submit`, and for `page=upgrade|upgrade_and_reboot` calls `upgrade()` at
`0x8eb8`. `upgrade()` parses the multipart body until a part header containing `Content-Type:`
(`application/octet-stream`), then runs the update chain on the remaining bytes:

| Address (file offset) | Call |
|---|---|
| `0x902c` (`0x102c`) | `ota_isValidTypeHdr_fanvil(stdin, &hdr, errfn, pidcheck)` — `pidcheck` = (`name` == `not_match`) |
| `0x9044` (`0x1044`) | `ota_flash_partition_get_table()` — `fread(568)` from `/dev/mtd0` |
| `0x908c` (`0x108c`) / `0x90f0` (`0x10f0`) | `ota_ProgramApp()` (type 0) / `ota_ProgramBoot()` (type 1) |
| `0x90bc` (`0x10bc`) | `ota_switchSides()` — activates the newly written bank |
| `0x912c` (`0x112c`) | `system("reboot")` when `page=upgrade_and_reboot` |

![image](image/2.png)

**3. What `libota.so` checks — CRC-32 and an optional product id, no signature.** The library defines no
crypto routine (`readelf -sW`: only `bcm_crc32*`, `ota_Crc*`, `ota_isValid*Crcs`; `strings`: no sign/rsa/cert).
`ota_isValidTypeHdr_fanvil` (`0x51a0`) reads the 0x60-byte wrapper and compares the 4 ASCII bytes at wrapper
offset `0x3c` with `/etc/product` (`6926`) **only when its `pidcheck` argument is non-zero, i.e. only when
the request itself carries `name=not_match`** (`0x5240`); it then accepts the header on magic `0x7d9f8001`
plus a CRC-32 (`0x5360-0x5378`).
`ota_ProgramApp` (`0x4d10`) accepts the 148-byte `AppHdr` on a CRC-32 (`ota_CrcAppHdr`, `0x4d70-0x4d7c`) and,
after writing kernel and rootfs, compares two CRC-32 values with the header (`ota_isValidAppCrcs` at `0x3d90`, called at `0x4f98`).
`bcm_crc32_noinv(init, buf, len)` is the table-driven CRC-32 without final inversion (`zlib.crc32 ^ 0xffffffff`).
![image](image/3.png)

Container layout of the `.z` file (header fields big-endian) and the formulas, all recomputed and matching
the vendor image: wrapper `0x00-0x5f` (ASCII product id at `0x3c` = `6926`); `TypeHdr` at `0x60`
(`u32 magic`, `u32 type`, `u32 crc = crc32_noinv(LE magic ‖ LE type)` = `0x33134a12`); `AppHdr` at `0x6c`
(`kernel crc`, `kernel size` `0x289450`, `rootfs crc`, `rootfs size` `0x2500000`, date/name at `+0x14`,
`crc` at `+0x90` = `crc32_noinv(ntoh(first 16 bytes) ‖ raw[0x10:0x90])` = `0xae975780`); kernel at `0x100`
(CRC `0x2f0dc931`), UBI rootfs image at `0x289550` (CRC `0xecb7a80d`). No field of the file holds a
signature, a hash chain or a version constraint that is not covered only by these CRC-32 values.

**4. Forging.** `poc/zforge.py forge vendor.z forged.z` writes 22 attacker-chosen bytes into the unused
`0xFF` padding at the end of the rootfs payload (`0x277c550`) and restamps the CRC-32 fields. The result
differs from the vendor file in 30 bytes (4 rootfs CRC, 4 header CRC, 22 payload) and passes every check
above; `restamp(vendor) == vendor` is asserted first, so the tool reproduces the vendor's own values.

**5. Other entry points (static, from the original analysis; not re-verified here).** The authenticated web
UI (`XGUI`), auto-provisioning / auto-upgrade from a configurable URL, TR-069 and `upgrade-flash` all end in
`ota_file_upgrade_from_fp` and accept the same unsigned container.

## Proof of Concept
Against a phone in recovery mode (not executed on hardware — no device was available; both request forms were
exercised against the emulated device in the next section):

```sh
python3 poc/zforge.py forge x7-6926-P0.18.21-2.0.5-3845T2020-05-09-20.38.45.z forged.z   # CRC-32 restamp
# a) wrapper kept: the 4 ASCII bytes "6926" are compared with /etc/product
curl -s -F "filename=@forged.z;type=application/octet-stream" \
  "http://192.168.1.179:8080/cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit&name=not_match"
# b) wrapper stripped: the product-id compare is not even reached
python3 poc/zforge.py inner forged.z forged_inner.bin
curl -s -F "filename=@forged_inner.bin;type=application/octet-stream" \
  "http://192.168.1.179:8080/cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit"
```

Reproduction on the server (`poc/README.md`): `poc/run_fullsystem.sh` boots the vendor rootfs and sends the
requests; `poc/run_qemu_user.sh` drives the vendor CGI and the vendor CRC functions under `qemu-arm`.
Raw captures: `poc/evidence/`.

## Emulation Verification
**Level 1 — full-system QEMU** (`qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a15 -m 512M`, Debian
`vmlinuz-6.1.0-50-armmp`, initramfs = unmodified vendor rootfs + a lab overlay, vendor `/sbin/init` → `rcS`).
The vendor kernel (3.4.74, BCMRING) does not start on the `virt` machine, so a generic kernel is used. The
only boot-time intervention is `S034lab-post`, which sets the two flags `udev:24-25` would set after the key
press; `/nvdata` and `/userdata` are tmpfs. The vendor scripts then start `httpd -h /webroot -p 8080`
(PID 350, `:::8080`), ready 23 s after launch. Requests were sent to the host-forwarded port; none carried an
`Authorization` header, cookie or session:

| # | Request (no credentials) | Real response |
|---|---|---|
| 1 | `GET /html/top.html` (control) | `HTTP/1.0 401 Unauthorized`, `WWW-Authenticate: Basic realm="Web Server Authentication"` |
| 2 | `GET /cgi-bin/ota-upgrade-cgi` | `HTTP/1.0 200 OK` + CGI status page (flash / boot version info) |
| 3 | `POST …?page=upgrade&action=submit&name=not_match`, 300 × `A` | `Software Upgrade Failed -PID not match (65656565)...` |
| 4 | same URL, vendor image with product id `6927` | `Software Upgrade Failed -PID not match (54575055)...` |
| 5 | same URL, vendor image `74c85293…` (41.5 MB, 5.0 s) | `Software Upgrade Failed - cannot read partition table...` |
| 6 | same URL, `forged.z` | `Software Upgrade Failed - cannot read partition table...` |
| 7 | `…?page=upgrade&action=submit` (no `name`), `forged_inner.bin` | `Software Upgrade Failed - cannot read partition table...` |

Rows 5–7 stop where the VM has no flash: `/dev/mtd0` does not exist, so the partition table cannot be read.
They show that the genuine and the forged image are treated identically up to that point. The product-id
compare is requested by the client (`name=not_match`): it rejects row 4 and passes for `forged.z`, which
keeps the four bytes `6926`; row 7 does not request it. The CGI's own log on `/dev/console`
(`OTA started (upgrade) from [::ffff:192.168.1.1]`, `OTA Error: …`) is captured in the same run.
![image](image/4_emulation.png)

**Level 2 — qemu-user, vendor binaries unmodified.** With a 568-byte lab partition table bound to `/dev/mtd0`
the CGI reaches `ota_ProgramApp()`: the genuine image and `forged_inner.bin` both pass the header CRC-32 and
the size check and stop at `Software Upgrade Failed. Cannot write control block...` (no flash); a control
image with one `AppHdr` byte changed and the CRC not restamped is rejected with
`Software Upgrade Failed - APP file header bad crc 0xae975780`. The payload gate itself was then called with
the vendor's own functions (`poc/crc_gate.c`, freestanding, linked against the firmware's `libota.so`):
`ota_isValidAppCrcs()` returns 1 for the vendor image and for `forged.z` (rootfs CRC `0xff9d3340`), and 0
with `Software Upgrade Failed. fcrc 0xecb7a80d != 0xff9d3340` for the forged payload behind the un-restamped
vendor header. The Level 2 runs were jailed with `bwrap` (no network / IPC / UTS namespace, host file system
read-only, private `/tmp`); the QEMU VM had `restrict=on` user networking bound to 127.0.0.1.
![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| `/cgi-bin` needs no credential, `/html` does | Confirmed (rows 1–2) |
| Product id is compared with `/etc/product` | Confirmed, but only when the request says `name=not_match` (rows 3–4 vs 7) |
| Header / payload integrity = CRC-32 only, attacker-restampable | Confirmed up to the payload gate (`APP file header bad crc` control; `ota_isValidAppCrcs` = 1 for `forged.z`) |
| Forged image is programmed and activated | **Not exercised**: `ota_ProgramImage` / `ota_switchSides` need NAND, MTD ioctls and a control block that QEMU cannot provide; the forged rootfs was not booted |

## Impact
An attacker who reaches a recovery-mode X7 on TCP 8080 installs arbitrary kernel + rootfs images: persistent
code execution as root, eavesdropping on calls, use as a network foothold, or a permanently bricked phone.
No secret, key or vendor tool is needed (CRC-32 and a 4-byte string), and the same weakness lets anyone who
can answer the normal-mode provisioning / auto-upgrade / TR-069 requests push unsigned firmware.

## Suggested Remediation
1. Require authentication for `/cgi-bin/*` on the recovery-mode `httpd` (per-device credential or a
   session-bound token), or bind it to a service interface only.
2. Sign firmware images (e.g. Ed25519/RSA-2048 over the full container) and verify the signature against a
   public key stored outside the updatable rootfs in `libota.so` before any flash write and in the bootloader.
3. Bind the product id and a monotonic version into the signed data and enforce them server-side, so that
   images for other models and downgrades are rejected.

## Verification notes
Re-verified on 2026-12-29 against the firmware file (read-only, SHA-256 as above): UBIFS rootfs extracted
with `ubireader`; `/etc/httpd.conf`, `etc/init.d/udev:14-28`, `etc/init.d/onephone_apps:279-288`,
`webroot/html/ota.html:82,110,116,123`, `/etc/product` = `6926`, annotated `llvm-objdump` listings of the CGI
and `libota.so`, and recomputation of every CRC field. Corrections to the original analysis report:
- `ota-upgrade-cgi` `main()` is at `0x91c8` (file offset `0x11c8`) and `upgrade()` at `0x8eb8`; `0x8a84` is
  the ELF entry point (`_start`). The offsets `0x102c/0x1044/0x108c/0x10f0/0x10bc` of the report are correct.
- The `AppHdr` CRC the report could not reproduce is `ota_CrcAppHdr` = `bcm_crc32_noinv(0xffffffff, hdr, 0x90)`
  over the header after `ota_ntoh_AppHdr` swaps the words at `+0`, `+4`, `+8`, `+0xc` (date and name bytes raw).
- The product-id compare is **not** unconditional: it runs only when the query string contains
  `name=not_match`; otherwise the CGI reads the `TypeHdr` from offset 0, i.e. the caller sends the image
  without its 0x60-byte wrapper and no product id is ever compared. The stock form (`ota.html:110`, no `name`
  parameter) therefore rejects the wrapped download with `Invalid OTA file header` and expects the inner image.
- New: the multipart part must carry a `Content-Type:` header line (the form sends `application/octet-stream`),
  its field name is not evaluated, and `system("reboot")` follows a successful `page=upgrade_and_reboot`.
Not re-verified: the other update entry points (XGUI, auto-provisioning, TR-069), the bootloader, and the
USB script `fwupg.sh` quoted by the original report. Earlier boot-only evidence of the same rootfs:
`emulation_evidence/` (read-only GET probes, no upload).

## References
- Firmware URL: https://download.fanvil.com/Firmware/Release/X7/2020-05-20/x7-6926-P0.18.21-2.0.5-3845T2020-05-09-20.38.45.z
- Firmware ID: B10-17 — analysis: `state/batch_10_reports/B10-17/report.md` (verdict NO_VERIFY)
- Tools and captures: `poc/` (`zforge.py`, `run_fullsystem.sh`, `vm_poc.py`, `run_qemu_user.sh`, `crc_gate.c`, `evidence/`)

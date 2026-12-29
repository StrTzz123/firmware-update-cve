# Upvel UR-825AC — Firmware update chain has no cryptographic signature verification (magic + forgeable additive checksum only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (7.5 with UI:N on devices where the optional scheduled auto-update is enabled) |
| Affected firmware | fw-UR_825AC_UPVEL-12.07.16.bin (12.07.16; `/etc/version`: "RTL819xD v1.0 -- Tue Jul 12 15:51:31 MSK 2016", "Upvel SDK v1.1.0.5-r") |
| SHA-256 | d677f04d03b98b1382ee2be9c43c17afd3e462efebe6d76768e572a0e2d15560 |
| Vendor | Upvel |
| Firmware ID | B13-27 |
| Report date | 2026-12-28 |

## CVE Submission Summary
The Upvel UR-825AC firmware update mechanism performs no cryptographic signature verification, relying only on section magic values, forgeable additive checksums, or an MD5 list fetched over plain HTTP from the same source as the image. An on-path attacker or an attacker with web administration credentials can therefore flash a persistent, attacker-controlled kernel and rootfs that execute as root at boot.
- **Affected Product & Firmware:** Upvel UR-825AC, firmware 12.07.16 (`fw-UR_825AC_UPVEL-12.07.16.bin`).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); related CWE-295 and CWE-78 in `/bin/sclient`. CVSS 3.1: 7.5 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/bin/image_upgrade` (`main` @ `0x401b30`, verification loop `0x401d8c–0x401fb4`), web/cloud/TR-069 update entry points, and `/bin/sclient` package handler (`0x401810–0x40191c`).
- **Attack Vector & Preconditions:** On-path interception, DNS hijacking, or control of the update host (AC:H), or possession of web admin credentials (default `admin/adminupvel`); scheduled auto-update is opt-in (UI:R).
- **Confirmed Impact:** Full-system QEMU execution of the unmodified vendor updater confirmed acceptance and flash-partition writes of an attacker-modified rootfs and kernel, yielding persistent root compromise.

## Summary
The firmware of the Upvel UR-825AC (MIPS big-endian, Realtek RTL819xD SDK) is flashed without any authenticity
check. Every update path — web upload, upload from USB, "update from Internet", cloud-announced update, optional
scheduled auto-update, TR-069, factory tools — ends in code that only compares 4-byte section magics and an
additive 16-bit/8-bit checksum, or trusts an MD5 list downloaded from the same plain-HTTP URL. An attacker who
can intercept or redirect the device's update traffic (on-path position, DNS hijack) or who holds the web admin
credential (vendor default `admin/adminupvel`) can therefore flash an arbitrarily modified kernel and rootfs,
which run as root on the next boot: a persistent, full compromise. This was confirmed in full-system QEMU: the
vendor updater running inside the emulated device accepted an image whose rootfs was replaced by an
attacker-modified one and wrote it to the flash partitions.

## Vulnerability Details

### 1. Image format and the only integrity check
The firmware file is a chain of sections with 16-byte headers (`poc/rtkfw.py check` on the vendor file):

| offset | magic | +4 | +8 (burn offset) | +0xC (length) | 16-bit sum |
|---|---|---|---|---|---|
| 0x000000 | `cr6c` (boot stub @0x28 + LZMA kernel @0x2818) | 0x80500000 | 0x00014000 | 1350658 | 0x0000 |
| 0x149C12 | `r6cr` (rootfs, SquashFS 4.0/lzma @0x149C22) | 0x002d0000 | 0x00160000 | 5623810 | 0x0000 |

The chain ends exactly at end of file (0x6A6C24). `/bin/image_upgrade` (11,496 bytes, sha256 7fddaeb0…),
`main` @0x401b30, verification loop 0x401d8c–0x401fb4, checks each section for:
1. **magic** — `memcmp(hdr,"cs6c",4)` @0x401da4, `"cr6c"` @0x401dc4, `"w6cg"` @0x401de4, `"r6cr"` @0x401e08; anything else sets flag bit 1 → `Signature ERROR...Invalid File Format`;
2. **length** — `len < 0x800001` (0x401e60–0x401e88);
3. **checksum** — kernel/rootfs: sum of big-endian 16-bit half-words over `ceil(len/2)` half-words of the body must be 0 (loop 0x401ec0–0x401ed4); web pages: 8-bit byte sum (0x401f68–0x401f7c);
4. all sections pass → burn routine 0x400e0c (call @0x402098): the kernel/web section is written as header+body to `/dev/mtdblock0` (bank 0, open @0x401028) or `/dev/mtdblock4` (bank 1, @0x40100c) at the offset copied from header field +8 (`lseek` @0x4010b0); the rootfs body is written at offset 0 of `/dev/mtdblock1` (@0x400fec) or `/dev/mtdblock5` (@0x400ff0).

That is the whole verification: no key, no RSA/ECDSA, no SHA. The import table of `image_upgrade` is only
`open/read/lseek/write/malloc/free/memcmp/fstat/sync/system/apmib_set…`. The additive checksum is recomputed by
anyone who edits the image (`rtkfw.py forge` appends one 16-bit correction word per section).

![image](image/1.png)

### 2. Every entry point relies on the same check — or on less
| Entry point | Evidence | Integrity check |
|---|---|---|
| Web upload `POST /boafrm/formUpload` (`web/upload.htm:91`, file field `binary` :108) and `formUploadFromUsb` (:175) | boa 0.94.14rc21 with embedded `fmmgmt.c` flasher: `no sys signature at !` @0x6e6f4, `Image checksum mismatched! len=0x%x, checksum=0x%x` @0x66d54 | same magics + additive checksum |
| Web "update from Internet": hidden link `updatefirmwareinternet` (`web/upload.htm:173`) | boa handler runs `upvelconfig update_firmware` (boa string @0x5ffd0); `/bin/upvelconfig` @0x2388: `wget  http://trendwiki.ru/firmware/ur-825ac/fw.bin  -P /var && image_upgrade /var/fw.bin && sleep 2 && reboot` | plain-HTTP download → `image_upgrade` |
| Cloud-announced update (`web/update.htm`) | `/bin/sclient` writes `fwurl|id` to `/tmp/needupdate`; `web/title.htm:7-11` shows "Firmware update available!"; boa runs `autoupdate.sh` (boa string @0x6e548) | `bin/autoupdate.sh` below |
| Scheduled auto-update (user option, form `boafrm/UploadFirmwareShedule`, `web/upload.htm:121`) | boa runs `autoupdatetime.sh` (boa string @0x6e430) → crond → `autoupdate.sh` once a day | same |
| TR-069 `Download` | `/bin/cwmpClient`: `cs6c/cr6c/w6cg/r6cr` @0xad074–0xad10c, `Image Checksum Failed!` @0xab3d8 | same (re-verified on strings only) |
| Factory/update tools | `/lib/libeva.so`: `wget -O /var/linux.bin http://trendwiki.ru/%s` @0x5790 + `firmware/ur-825ac/linux.bin` @0x57c0 → `/dev/mtdblock4` @0x583c; `…/root.bin` @0x580c → `/dev/mtdblock1` @0x5ca4; `sleep 2 && reboot` @0x5cb4 | none at all |

`bin/autoupdate.sh` — the MD5 list comes from the same URL, over the same plain-HTTP connection, as the image:

![image](image/2.png)

The serial-console helper `/bin/upImage:11` invokes `image_upgrade fw.bin` without the required boot-bank argument. `image_upgrade` requires `argc >= 3` and otherwise exits with rc=1 (`please enter filename and bootbanks`), so that specific invocation path is non-functional in this build.

### 3. Related finding: the cloud client executes what the server sends (CWE-295 / CWE-78)
`/bin/sclient` (11,528 bytes, sha256 90296b32…), started at boot by `/bin/systemd` (`sclient&`), connects to
`https://upvel.com:443/tr069` (@0x4028fc). Its 76 dynamic symbols include `SSLv23_client_method`, `SSL_CTX_new`,
`SSL_CTX_ctrl`, `SSL_connect`, `SSL_get_peer_certificate`, `X509_NAME_print_ex` … but **no `SSL_CTX_set_verify`,
`SSL_get_verify_result` or `X509_verify_cert`**: the peer certificate is only printed (`Displaying the
certificate subject data:` @0x402770), so any certificate is accepted. The package handler (0x401810–0x40191c)
then runs, for a type-2 package, `puts("pakages type router PKG_TYPE_COMMAND")` and `system(pkg+0x30)` (call
@0x401860 → PLT 0x402260 → dynsym[70] = `system`), and for type 3 `sprintf(buf,"echo '%s|%s' >
/tmp/needupdate", fwurl, pkg+6)` + `system(buf)` (@0x401914), which feeds the update chain above with an
attacker-chosen URL.

![image](image/3.png)

## Proof of Concept
Everything is reproduced with Python standard library, `mksquashfs` and QEMU; no real device or network was touched.
1. Build the attacker firmware: vendor kernel/boot section byte-identical, rootfs = vendor rootfs + `bin/poc_backdoor`
   + three appended lines in `etc/init.d/rcS` (SquashFS/xz), wrapped with corrected additive checksums
   (`poc/build_evil_image.sh`, `poc/rtkfw.py forge`):
   ```
   $ python3 -I poc/rtkfw.py check poc_evil.bin          # the same test image_upgrade performs
     section @0x000000 magic=cr6c type=1 field+4=0x80500000 burn_off(+8)=0x00014000 len=1350658 checksum=0x0000 -> OK
     section @0x149c12 magic=r6cr type=3 field+4=0x002d0000 burn_off(+8)=0x00160000 len=5615618 checksum=0x0000 -> OK
     image_upgrade verdict: ACCEPT (all magic+checksum tests passed)
   ```
   `poc_evil.bin` (6,966,308 bytes) md5 `92d64d6b1453eaaf4bdb3b3559689c8f`; negative control `poc_bad.bin`
   (byte 1500000 inverted, checksum not recomputed) md5 `8666be090a0d735359dd853f80e864fe`.
2. Deliver it as an on-path attacker would: answer the device's `wget $FWURLBIN` / `wget $FWURLMD5`
   (`autoupdate.sh`) or the `trendwiki.ru` download with `poc_evil.bin` and a matching `fw.md5`. The device runs
   `image_upgrade` as root and reboots.
3. The vendor updater accepted the image and wrote the attacker's bytes to the flash partitions (see `Emulation Verification` below).

## Impact
An attacker with an on-path position (compromised upstream router, ARP/DNS spoofing, hostile ISP) or control of the
update hostnames — including the third-party plain-HTTP host `trendwiki.ru` — replaces the complete firmware:
kernel and rootfs with any backdoor, started as root by `rcS` at every boot. This yields full control of the router
and of the traffic behind it (credential capture, traffic tampering, pivoting into the LAN), survives reboots, and
can also brick the device. Whoever holds the web credential — including the vendor default `admin/adminupvel` —
can do the same through the upload and "update from Internet" functions. The missing certificate validation in
`sclient` additionally lets a MITM run shell commands as root without any user interaction.

## Suggested Remediation
1. Sign firmware images (e.g. Ed25519 or RSA-PSS over a manifest covering every section header field and body)
   and verify the signature against a public key stored in the boot loader before writing any flash partition;
   verify again at boot.
2. Fetch updates only over TLS with certificate validation; in `sclient` set `SSL_CTX_set_verify(…, SSL_VERIFY_PEER, …)`
   and check `SSL_get_verify_result`, and remove the `system()` execution of `PKG_TYPE_COMMAND` payloads.
3. Drop the hardcoded third-party update sources, cover header fields +4/+8 with the integrity check (they drive
   the flash write offset today) and force a change of the default web credential.

## Emulation Verification
- Setup: **full-system QEMU** (`qemu-system-mips -M malta -cpu 24Kf -m 256`) with kernel
  `vmlinux-4.19.0-21-4kc-malta` and the vendor 12.07.16 rootfs as initramfs: BusyBox init, vendor `rcS`, boa
  0.94.14rc21, and `/bin/image_upgrade` run unmodified. Flash partitions `/dev/mtdblock0/1/4/5` are backed by
  RAM-backed regular files sized to the target sections.
- Execution: `bash poc/emu/run_l1.sh <vendor.bin> <workdir> <outdir>` (`<workdir>` = output of `poc/build_evil_image.sh`)
  boots the VM and runs, after `rcS`, `image_upgrade /lab/poc_evil.bin 0`, followed by the negative control and the
  genuine image (`poc/emu/poc.sh`).

Guest serial console:

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Test case | Observed result |
|---|---|
| Forged image with attacker rootfs | `Linux CheckSum Complete,Get Image Right`, `Rootfs CheckSum Complete`, `burn kernel done`, `burn rootfs done`, `Rtk firmware update ok`, rc=0 |
| Attacker bytes written to flash partitions | `/dev/mtdblock1` md5 `710e58de…` = md5 of the attacker rootfs section; kernel area @0x14000 md5 `77caa2fd…` = kernel section |
| Checksum-mismatch negative control (`poc_bad.bin`) | `Rootfs checksum ERROR`, `Rtk firmware update fail`, rc=1, both partition hashes unchanged |
| Genuine vendor image (positive control) | `Rtk firmware update ok`, `/dev/mtdblock5` md5 `36134f9d…` = vendor rootfs section |
| Attacker-supplied `fw.md5` list | `md5sum -c` with the attacker's list returns `fw.bin: OK` |

A second VM run (`poc/emu/run_l1_web.sh`) confirmed that a factory-default device reports
`Router.updatetimeenable = null` with no crontab and no crond (scheduled auto-update is opt-in), and that
`GET /upload.htm` serves the upload page (9,056 bytes) when authenticated with the vendor default
`admin:adminupvel` (returning a 487-byte redirect page without credentials).

## References
- Firmware URL: ftp://ftp.ufanet.ru/pub/firmware/Upvel/UR-825AC/fw-UR_825AC_UPVEL-12.07.16.bin
- Firmware ID: B13-27
- CWE-494 Download of Code Without Integrity Check; CWE-295 Improper Certificate Validation

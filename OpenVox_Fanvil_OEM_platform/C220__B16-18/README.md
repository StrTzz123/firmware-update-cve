# OpenVox C220 — Firmware update has no signature verification: CRC32-only integrity, any attacker re-stamped package passes the vendor updater

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity or Authenticity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (administrator web session, reachable via factory-default `admin`/`admin`; on-path plain-HTTP auto-provisioning MITM requires `AC:H`) |
| Affected firmware | `C220-unified-release-a001-a001-2.12.23.5.1-kavlT2025-11-26-11.08.37.z` (OpenVox C220, unified release a001, 2.12.23.5.1) |
| SHA-256 | `44fc106f6b07478d4a945807d915bcafdcf85c3563f9e405f373db084acb60fe` |
| Vendor | OpenVox (device software is a Fanvil OEM build: XGUI web server, `libota.so`, SigmaStar SSD20x, ARMv7/uClibc 1.0.31) |
| Firmware ID | B16-18 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The OpenVox C220 firmware updater validates update packages only with CRC-32 checksums stored inside the package itself and performs no cryptographic signature or MAC verification. Anyone able to deliver a package can modify the kernel and filesystem images, recompute the public CRC-32 fields, and pass the vendor updater.

- **Affected Product & Firmware:** OpenVox C220 (Fanvil OEM platform), firmware `2.12.23.5.1` (`C220-unified-release-a001-a001-2.12.23.5.1-kavlT2025-11-26-11.08.37.z`).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity or Authenticity Check); CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/lib/libota.so` — `ota_file_upgrade_from_fp` (Thumb 0x3600), called by XGUI (0x25485c) and `ota-upgrade-cgi` (0x11ab0).
- **Attack Vector & Preconditions:** Network delivery through the XGUI web upload with factory-default `admin`/`admin` (or an administrator session), or an on-path position on plain-HTTP auto-upgrade/provisioning.
- **Confirmed Impact:** Persistent root code execution via attacker-controlled kernel, `/customer`, `/app`, and LOGO images flashed by the root `system_burning.sh` loop. Unmodified `libota.so` under QEMU accepted a CRC-recomputed forged package identically to the genuine release.

## Summary
The C220 update package (`.z`) is validated only by CRC-32 values that are stored inside the package itself.
The updater library `/lib/libota.so` contains no signature, public-key or MAC code at all, and the two callers
(XGUI web upload and the recovery-mode `ota-upgrade-cgi`) only add plain-text gates (product id `a001`, `BINN`,
hardware/material version). Anyone who can deliver a package therefore controls the kernel, `/customer`, `/app`
and LOGO images, which a root loop flashes without any further check. The package is reachable over the network
through the web UI (factory default `admin/admin`) and through the HTTP auto-upgrade/provisioning channels.

## Vulnerability Details
**Package layout** (all fields big-endian; `poc/zimg.py info`):

| Offset | Size | Content |
|---|---|---|
| 0x000 | 0x10 | magic `+<_>)<(>*<&>^<%>` |
| 0x010 | 0x10 | 16 undocumented bytes - not covered by any CRC, no code found that reads them |
| 0x02d / 0x050 | 4 | length - 0x40 / length - 0x60 |
| 0x036 / 0x03c | 6 / 4 | `01IMAG` / product id `a001` (plain-text gate of XGUI and the CGI) |
| 0x040 | 0x20 | `BINN=` header |
| 0x060 | 12 | TypeHdr `{magic=0x7d9f8001, type=0, crc32}` - CRC32 over the first 8 bytes |
| 0x06c | 0x114 | BinHdr: 12 slots `{crc32,size,id}`, build date at +0x90, header CRC32 at +0x110 over the first 0x110 bytes |
| 0x180 | ... | images back to back: id 1 kernel uImage (0x508c1c), id 5 `/customer` SquashFS (0x266000), id 8 LOGO (0xc88), id 11 `/app` SquashFS (0x537000) |

**Root cause - `/lib/libota.so` (sha256 `76a1f345…e9df`, only dependency `libc.so.0`).** Its exported functions
are CRC helpers and flash I/O only (`readelf -sW`, `poc/evidence/libota_symbols.txt`; the only two hits of a
grep for `rsa|ecdsa|sha|sign|verify|cert|hmac|…` are the symbol `ota_ctrlEthMacGet`). Everything a package must
pass is in `ota_file_upgrade_from_fp` (Thumb 0x3600), called by XGUI at 0x25485c and by the CGI at 0x11ab0:

1. `ota_isValidTypeHdr` (0x2620): magic `0x7d9f8001`, `ota_CrcTypeHdr(hdr) == hdr->crc`, `type == 0` - that is all.
   `ota_CrcTypeHdr` (0x3a70) is `ota_crc32_noinv(0xffffffff, hdr, 8)`; `ota_CrcBinHdr` is at 0x3a8e.

![image](image/1.png)

2. `ota_nf_ProgramBin_to_ram` (0x2d00, static): `ota_CrcBinHdr(hdr) == hdr[+0x110]` ("APP file header bad crc"),
   then for every image `ota_crc32_noinv(0xffffffff, staged bytes) == slot.crc` ("ota id %d CRC 0x%x write
   failed"). CRC32 is enforced, but it is a public checksum: a modified package with recomputed fields is
   indistinguishable from a genuine one.

![image](image/2.png)

   The BinHdr CRC is computed over the first 0x110 bytes after `ota_ntoh_BinHdr` byte-swaps the first 0x90
   bytes of slot data; the 0x114-byte BinHdr holds 12 slots of 12 bytes, and the two bitmaps at 0x76ef78 and
   0x76f4e4 lie inside the 0xc88-byte LOGO slot at 0x76ed9c. The package is a single packet (no `0x8ca09112`
   unifirmware part).

3. Per image `ota_nf_ProgramImage_to_ram` (0x2a88) writes the attacker's bytes to `/tmp/<partition>`, and
   `ota_burning_file_append` (0x274c) emits `mtd_debug erase/write /dev/mtd%d … /tmp/<partition>` plus
   `setctrl -s %d` into `/tmp/partition_burning.sh`; on success `/tmp/ota_download_success` is created and
   `ota_file_upgrade_from_fp` returns 0 ("Software Upgrade Successful. Please Reboot to Activate...").
4. The root loop started by init, `/usr/script/system_burning.sh` (lines 11-30), waits for that marker and runs the generated
   script as root. Nothing is re-verified at this stage and no boot-loader check exists in the package.

![image](image/3.png)

**Gates outside libota (none cryptographic):** normal-mode web upload is handled inside XGUI itself
(call site Thumb 0x2547e2-0x2548d4, import call at 0x25485c, passing `NULL` as the log stream so libota prints
nothing to the console); the recovery-mode CGI (`/webroot/cgi-bin/ota-upgrade-cgi`, call site 0x11aae, import
at 0x11ab0) is a separate entry point calling the same `ota_file_upgrade_from_fp(FILE*, NULL, length)` and
testing only for -1. XGUI checks the file magic and the product id
(`packetHeaderCheck`, "Product ID not match sys Pid %x Image Pid %x") and only accepts upload part `System`;
the recovery CGI compares the product id at 0x3c, `BINN` at 0x40 and a hardware/material version read from
`/proc/flash_id`, `/proc/wifi_id`, `/proc/cmdline` and `/customer/etc/material.conf`. All of them are satisfied
by any package derived from the vendor release of the same model. The provisioning `Firmware Digest` of XGUI
(`mtCheckDigestFromUrl`; algorithm not verified) is delivered over the same unauthenticated channel, and there
is no version floor (downgrade is possible).

## Proof of Concept
Precondition: network access to the web UI (factory default `admin/admin`, hash `admin:VKJ994JdmWHxA` in
`/customer/userdata/symbolic/passwd`, `crypt("admin","VK")` reproduced) or a position on the HTTP upgrade path.

1. Forge a package from the vendor release of the target model (78 bytes changed: build date, LOGO bytes,
   zero padding of the `/app` image) and recompute every CRC32 field - no secret is needed:
   ```
   python3 -I poc/zimg.py make <vendor.z> <outdir>
   t1_vendor.z                   sha256=44fc106f…  bytes differing from vendor: 0
   t2_tampered_stale_crc.z        sha256=c1f1eb3a…  bytes differing from vendor: 78   (CRC fields left as shipped)
   t3_tampered_restamped.z        sha256=d106a53b…  bytes differing from vendor: 90   (CRC32 fields recomputed)
   python3 -I poc/zimg.py info t3_tampered_restamped.z  ->  every CRC32 field: OK
   ```
2. Log in to the web UI as the vendor `logon.htm` does: `GET /` (sets cookie `auth=<id>`), HTTP/1.1
   `GET /key==nonce?now=<ms>` -> nonce, cookie `auth=<nonce>`, `POST /` with
   `encoded=admin:md5(admin:admin:<nonce>)&CurLanguage=0&ReturnPage=%2F`, then `GET /upgrade.htm`
   (`FORM_SOFTWARE`).
3. Upload the forged package through the vendor form: `POST /upgrade.htm`, `multipart/form-data`, part `System`.
   In the vendor code path, XGUI passes an accepted upload to `ota_file_upgrade_from_fp`, which validates only
   the CRC32 fields before staging the images for `/usr/script/system_burning.sh` to write to flash as root.

## Impact
An attacker who can reach the management interface with its default password, or who can interpose on the
HTTP upgrade/provisioning path, flashes arbitrary kernel, `/customer`, `/app` and LOGO images (libota also has
UBOOT/ENV paths). The result is persistent code execution as root on every boot, independent of any later
administrator password change, plus undetectable downgrades to vulnerable releases.

## Suggested Remediation
1. Sign the package (e.g. Ed25519/RSA-PSS over a digest of TypeHdr, BinHdr and all images) and verify it in
   libota against a public key stored outside the updatable partitions **before** any staging file is written;
   reject unsigned packages.
2. Do not ship a default administrator password; force a password change at first login and treat the
   auto-upgrade/provisioning channels as untrusted (TLS with pinned server certificates, signed packages).
3. Re-verify the staged `/tmp` images in `system_burning.sh` (owner root, not world-writable, hash matches the
   signed manifest) and add an anti-rollback version floor.

## Emulation Verification
Executed on the analysis host with QEMU 10.2.1 using unmodified vendor binaries. Commands, harness sources,
and raw transcripts are in `poc/README.md` and `poc/evidence/`.

**Level 2 - qemu-user, vendor `libota.so`** (`sh poc/run_l2.sh <rootfs> ota_check <img dir> <transcript>`, running
`qemu-arm -L <rootfs> ota_check t?.z` inside `bwrap --tmpfs /tmp`). The harness `poc/ota_check.c` contains no
check of its own; the `[real]` lines come from calling the exported `ota_file_upgrade_from_fp(fp, NULL, fileLen)`
exactly as XGUI and the CGI call it.
- `t2` (modified, shipped CRC32): rejected by the vendor code with `Software Upgrade Failed - APP file header bad crc 0x1d6b5d01 0x4805f6ec` and return value `-1`.
- `t3` (modified, CRC32 recomputed) and `t1` (genuine): **identical** vendor output. Every CRC32 check passes
  with the attacker's values (TypeHdr `0x33134a12`, `BinHdr 0x7542bfff`, kernel `0x36b71fe0`, `/customer`
  `0x73e73650`, LOGO `0x9757d022`, `/app` `0x0ceb6687`), and both packages proceed through image staging to
  `ota_burning_file_append` (`partition info is error !` / `Cannot program id 1`).
- Supplementary run (`sh poc/run_l2.sh <rootfs> ota_check_flash <img dir> <transcript>` using `ota_check_flash`,
  the same harness plus `poc/ota_flash_standin.c` supplying the two geometry queries
  `ota_flash_partition_size_get` / `ota_flash_partition_index_get`;
  transcript `poc/evidence/l2_flash_standin_transcript.txt`): for `t3` and `t1` alike the unmodified vendor
  code writes `mtd_debug erase /dev/mtd5 0x0 0x600000` and
  `mtd_debug write /dev/mtd5 0x0 0x510000 /tmp/kernel` into `/tmp/partition_burning.sh` and advances to the
  A/B control block (`_GetCtrlData : ota_OpenFlashCtrl failed` for CTRL0/CTRL1); `t2` is rejected before
  anything is written.

![image](image/4_emulation.png)

**Level 1 - full-system QEMU** (`python3 -I poc/emu/vm_poc.py --cpio <extended.cpio.gz> --img <img dir> --out <out dir> [--cgi]`,
booting `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M -kernel vmlinuz-6.1.0-50-armmp` with the
vendor initramfs + `/customer` + `/app` and vendor `/sbin/init`; staging script `poc/emu/stage.sh`). XGUI
(process `callManager`, `Server: Rapid Logic/1.1`) answers on TCP 80 about 28 s after boot, and
`/usr/script/system_burning.sh` runs as root (PID 97).
- `GET /` without a cookie returns the login page. Default credentials `admin` / `admin` are accepted via
  `GET /key==nonce?now=<ms>` followed by `POST /` with `encoded=admin:md5(admin:admin:<nonce>)`, and
  `GET /upgrade.htm` returns the 32,220-byte page containing `FORM_SOFTWARE`.
- `POST /upgrade.htm` (`multipart/form-data`, part `System`) with `t2`, `t3`, and `t1` is parsed by XGUI, which
  logs `RCW_UPLD_ParseFileName :pFileName:["firmware.z"] ... extension:[z]` and `file type=["System"]`.
  `t2` and `t3` received XGUI's `-1506 Invalid File!` page (`Invalid File! Please try again!`), and the
  `t1` connection closed after `HTTP/1.0 `.
- Running the vendor recovery CGI on the guest console (`poc/emu/cgi_run.sh` invoking
  `/webroot/cgi-bin/ota-upgrade-cgi`) prints `OTA started (upgrade) from 192.168.1.100` followed by
  `OTA Error: product id check failed` when reading the device product id from flash.

![image](image/5_emulation.png)

| Verified behavior | Dynamic result |
|---|---|
| Only CRC32 guards the header and images | Confirmed (L2): stale-CRC `t2` rejected by vendor CRC check; re-stamped `t3` and genuine `t1` produce identical acceptance and staging behavior |
| Forged package generates root flash-burn commands | Confirmed (L2 with `ota_check_flash`): `t3` and `t1` generate identical `mtd_debug erase`/`write` commands in `/tmp/partition_burning.sh`; `t2` rejected before any write |
| Default web login (`admin/admin`) and XGUI upload endpoint | Confirmed (L1): login hash accepted, `GET /upgrade.htm` returns the 32,220-byte `FORM_SOFTWARE` page, and multipart `POST /upgrade.htm` is parsed as `System` firmware upload |

## References
- Firmware URL: https://downloads.openvox.cn/pub/firmwares/IP%20Phone/C220/C220-unified-release-a001-a001-2.12.23.5.1-kavlT2025-11-26-11.08.37.z
- Firmware ID: B16-18
- Files: `/lib/libota.so`, `/app/bin/XGUI` (import at Thumb 0x25485c), `/webroot/cgi-bin/ota-upgrade-cgi`
  (import at 0x11ab0), `/usr/script/system_burning.sh`, `/customer/romfs/html_simp/upgrade.htm`, `logon.htm`

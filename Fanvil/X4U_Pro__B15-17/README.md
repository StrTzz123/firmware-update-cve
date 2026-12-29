# Fanvil X4U Pro — Firmware update chain never verifies a signature (CRC32 only): an attacker-built image passes the vendor updater

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); related: CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated web administration upload; `7.5` `AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` for an adjacent on-path attacker against plain-HTTP provisioning, or `8.1` with `AV:N` — static evidence only) |
| Affected firmware | `x4upro-fanvil-release-ff01-6903-2.12.26.4-krnlvUT2026-09-18-17.00.57.z` (2.12.26.4; Fanvil OEM platform, SigmaStar SSD20x, ARMv7 hard-float, glibc 2.30) |
| SHA-256 | `fff24bb76db897aceac92413ca1d1167caae7eaa0b92c91e99911034568f1ea7` |
| Vendor | Fanvil |
| Firmware ID | B15-17 |
| Report date | 2026-12-29 (CST) |

## CVE Submission Summary
Fanvil X4U Pro firmware 2.12.26.4 does not cryptographically verify firmware signatures on any update path; integrity relies solely on CRC-32 checksums stored inside the attacker-supplied image. An attacker with web administration access (including the default `admin/admin` credentials) or an on-path position against plain-HTTP firmware downloads can supply a modified image that passes the vendor updater's integrity checks. Emulation confirmed that the live vendor web updater accepts a tampered, CRC-restamped image past its outer header and `TypeHdr` checks.
- **Affected Product & Firmware**: Fanvil X4U Pro, firmware 2.12.26.4 (`x4upro-fanvil-release-ff01-6903-2.12.26.4-krnlvUT2026-09-18-17.00.57.z`, SHA-256 `fff24bb76db897aceac92413ca1d1167caae7eaa0b92c91e99911034568f1ea7`).
- **Vulnerability Type & CWE**: CWE-494 (Download of Code Without Integrity Check), related CWE-347; CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `/lib/libota.so` — `ota_file_upgrade_from_fp` (0x682d), `ota_isValidTypeHdr` (0x5283), `ota_ProgramBin` (0x5f71); reached from XGUI `packetUpdateFullImageFromFd` (0x3255e1) via `POST /upgrade.htm`.
- **Attack Vector & Preconditions**: Authenticated web administration firmware upload (default `admin/admin` accepted; no credential-less upload path found), or an on-path attacker against plain-HTTP auto-upgrade/provisioning downloads.
- **Confirmed Impact**: Bypass of firmware authenticity checks, allowing a CRC-consistent modified kernel/filesystem image to pass the updater and potentially achieve persistent root code execution or brick the device.

## Summary
Firmware 2.12.26.4 of the Fanvil X4U Pro never verifies a signature on firmware images. Every update path ends in
`/lib/libota.so: ota_file_upgrade_from_fp`, whose only integrity checks are fixed magic strings and plain CRC-32 values that are
stored inside the image itself. An attacker who can supply an image — through the web UI (where the vendor default `admin/admin`
is accepted) or from an on-path position against the plain-HTTP auto-upgrade/provisioning download — can pass a modified kernel
and filesystems past the updater's integrity checks: disassembly shows `libota.so` `pwrite`s CRC-matching entries to the inactive
A/B flash bank and flips the boot control block. Dynamic testing confirmed that the live XGUI → `libota.so` web update path accepts
a modified, CRC-restamped image through `packetHeaderCheck` and `ota_isValidTypeHdr`, and that recomputed header and payload CRCs
match the vendor `libota.so` CRC-32 routines.

## Vulnerability Details
**1. The image is authenticated by nothing but CRC32.** The `.z` file is two packets. All multi-byte fields are big-endian;
`crc32_noinv` is the reflected CRC-32 with init `0xFFFFFFFF` and no final XOR (`zlib.crc32(data) ^ 0xFFFFFFFF`).

| Offset | Size | Content | Integrity control (all attacker-recomputable) |
|---|---|---|---|
| 0x000 | 16 | magic `+<_>)<(>*<&>^<%>` | `memcmp` in XGUI `packetHeaderCheck` (0x3254f1) |
| 0x010 | 0x40 | packet header, product id `6903` at +0x3c | `strncmp` with the device pid / group id (`1001`/`1002` are always accepted) |
| 0x040 | 0x20 | `BINN=` header | `memcmp("BINN")`, hardware "material" gate in the CGI |
| 0x060 | 12 | TypeHdr `{0x7d9f8001, type 0, crc32}` | `ota_CrcTypeHdr` = CRC32 of the first 8 bytes |
| 0x06c | 0x108 | BinHdr: 11 × `{crc32, size, id}`, date at +0x84, crc at +0x104 | `ota_CrcBinHdr` = CRC32 of the first 0x104 bytes |
| 0x174 | 0x24af60 | id 1: uImage kernel (LZMA) | entry CRC32, compared after `pwrite` |
| 0x24b0d4 | 0x1454000 | id 3: rootfs SquashFS (init, `/webroot`, `/lib/libota.so`, XGUI) | same |
| 0x169f0d4 | 0x65a000 | id 6: `/config` SquashFS | same |
| 0x1cf90d4 | 0x60000 | id 8: firmwarefs (logos) | same |
| 0x1d590d4 | 0x20 | uniTypeHdr `{0x8ca09112, type 1, count 1, crc32}` | `ota_Crc` = CRC32 of the first 0x1c bytes |
| 0x1d590f4 | 0x18 | uniPidHdr, raw bytes `3096` (`6903` in memory after `ota_ntoh_uniPidHdr`), crc32 at +0x14 | `ota_Crc`; then `memcmp` with the 4-byte device pid |
| 0x1d5910c | 0x108 | BinHdr of packet B | `ota_CrcBinHdr` |
| 0x1d59214 | 0x2c2000 | id 5: `/customer` SquashFS (`fv_0_boot.sh`, `x_app_init.sh` → starts XGUI) | entry CRC32 |

`poc/craft.py info` recomputes every stored value from the vendor image (`poc/evidence/craft_info_vendor.txt`), and
`restamp(vendor) == vendor` byte for byte. Both header CRCs are computed over the header after `ntohl()` byte-order swapping, and
`ota_Crc` covers `len − 4` bytes after a partial swap (`uniPidHdr` stores raw bytes `3096` on disk, becoming `6903` in memory after
`ota_ntoh_uniPidHdr`). In `.rodata`, `0x621908` holds the string `1001` followed by the 16-byte magic string at `0x62190c`.
There is no signature, key or certificate anywhere in the chain.

**2. `libota.so` (sha256 `47c2e2fd…7501a`) checks magic and CRC32, nothing else.** Its undefined symbols are only libc
(`pwrite`, `pread`, `ioctl`, `fread`, …; `poc/evidence/libota.dynsym.txt`). `ota_isValidTypeHdr` (0x5283) requires magic
`0x7d9f8001`, a matching header CRC32 and type 0:

![image](image/1.png)

`ota_ProgramBin` (0x5f71) requires the BinHdr CRC32, checks only that each entry's size fits the flash partition, streams the entry
to `/dev/mtdN` (`ota_ProgramImage` 0x53c5, `pwrite` at 0x5a0c) and compares the CRC32 summed over the bytes it has just written
with the value taken from the same image (0x62f2–0x62f8). A CRC mismatch is the only thing an attacker has to avoid:

![image](image/2.png)

**3. All entry points call the same routine, and it activates the new bank immediately.** `ota_file_upgrade_from_fp` (0x682d) runs
`ota_isValidTypeHdr` → partition table → `ota_ProgramBin` → the "unifirmware" handler (0x655d, packet B) → `ota_switchSides`
(0x5b95, A/B control block) → `ota_setUpgraded(1)` → `Software Upgrade Successful. Please Reboot to Activate...`.

![image](image/3.png)

- **Web UI (verified dynamically).** `/customer/romfs/html_simp/upgrade.htm:78-96` posts the file as multipart part `System` to
  `/upgrade.htm` (`config.js`: `isUpgradeByBase: 0`). XGUI's `packetUpdateFullImageFromFd` (0x3255e1) calls `ota_file_upgrade_from_fp`
  at 0x32630e and, unless the return value is −1, logs `ota update bin ok` and creates `/userdata/upgraded`.
- **Legacy CGI.** `/webroot/cgi-bin/ota-upgrade-cgi` (sha256 `e206fbf1…e719`) calls the same function at 0x11ff4 and runs
  `system("reboot -f")` (0x12038). No start-up script of this firmware launches BusyBox `httpd`, so the CGI was analysed statically only.
- **Other channels (strings/imports only).** Auto upgrade (`Upgrade Server 1/2`, `SYS_UpgradeServer`, `http://%s:%s%s` at XGUI file offset 0x4b4ca4,
  `fwCheck*`), TR-069 (`rpc.expansion.upgradeBegin/upgradeData/upgradeEnd`) and USB auto-provisioning all end in the same routine.

**Attacker model / preconditions.** (a) Access to the phone's web administration: XGUI requires a challenge-response login
(`GET key==nonce`, `POST encoded=user:md5(user:password:nonce)`, session cookie `auth=`), and the factory default `admin/admin` is
accepted by the emulated device. An upload without a session cookie is dropped by the server (connection reset), so no credential-less
web path is known. (b) Static evidence only (not tested dynamically): an adjacent on-path attacker (`AV:A/AC:H`, e.g. LAN ARP/DHCP/DNS
spoofing) or an upstream network attacker / compromised upgrade server (`AV:N`) against a device configured to fetch firmware over plain HTTP.

## Proof of Concept
`poc/craft.py make <vendor.z> _work/img <rebuilt /customer SquashFS>` produces `t1_vendor.z` (untouched), `t2_tampered_stale_crc.z`
and `t3_tampered_restamped.z`. The attacker changes are a marker line at the top of `/customer/x_app_init.sh` (the script the vendor
boot chain runs before starting XGUI), the build-date string in the BinHdr and the `mkfs_time` field of the rootfs SquashFS
(2,466,708 differing bytes; `poc/evidence/craft_make.txt`):

| Image | sha256 | CRC32 fields | Result |
|---|---|---|---|
| t1_vendor.z | `fff24bb76db897aceac92413ca1d1167caae7eaa0b92c91e99911034568f1ea7` | as shipped | vendor image |
| t2_tampered_stale_crc.z | `247959089d6432f8eacb222a622fef11c5ce9004d716bf5bd966234cdc23a17b` | as shipped | rejected (`APP file header bad crc`) |
| t3_tampered_restamped.z | `76d66c91c96060e5c8824f21530cce3b55219affa02b962c0e57514a5ba50aec` | recomputed | accepted by XGUI + `ota_isValidTypeHdr` (L1) and all `libota.so` CRC helpers in `ota_check` (L2) |

The exploit request is what `upgrade.htm` sends, without the browser: log in, then
`POST /upgrade.htm` with `Content-Type: multipart/form-data` and one part named `System` holding `t3_tampered_restamped.z`.
`poc/emu/vm_poc.py` performs exactly these steps against the emulated phone (see `Emulation Verification` below).

## Impact
The image carries the kernel and every filesystem, including the scripts that start the phone application. Unless the
out-of-image bootloader enforces an independent cryptographic signature check, an attacker with administrator web access — or an
on-path position if plain-HTTP provisioning is used — can flash a modified image to obtain persistent root code execution on the
phone (call/SIP credential interception, audio/network access) or brick the device with a CRC-consistent broken image. Independently,
no monotonic version or anti-rollback counter comparison was found in `libota.so`, allowing older firmware versions to be re-installed.

## Suggested Remediation
1. Sign every image (all header and payload bytes of both packets) with a vendor key, e.g. Ed25519 or ECDSA P-256, and verify the
   signature in `libota.so` before the first `pwrite` — and again in the bootloader before booting — against a public key stored in
   read-only/OTP storage; reject unsigned images on every entry point (web, auto upgrade, TR-069, USB).
2. Enforce a first-boot password change for the web administration, serve auto-upgrade and provisioning over TLS with certificate
   validation, and record an anti-rollback counter in the A/B control block.

## Emulation Verification
**Level 1 — full-system QEMU (acceptance by the live web updater).** QEMU 10.2.1,
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512`, Debian `vmlinuz-6.1.0-50-armmp` and an initramfs holding the three
vendor filesystems at their firmware mount points (`/`, `/config`, `/customer`) plus the default `/userdata`, booting the vendor
`/sbin/init` → `rcS` → `x_app_init.sh` → XGUI (PID 300, listening on TCP 80). Only `/init`, five virtio modules and a
simple-framebuffer DTB node were added; no vendor file was changed. Command (`poc/emu/stage.sh`, `poc/emu/make_dtb.py`,
`poc/emu/vm_poc.py`, argv in `poc/evidence/l1_fullsystem_run3/argv.txt`):

![image](image/5_emulation.png)

The web server answered after 41 s. `admin/admin` logged in, `GET /upgrade.htm` returned the 32,122-byte upgrade page, and the
authenticated upload of `t3_tampered_restamped.z` (HTTP 200, 15.25 s) was processed by vendor code: XGUI parsed the file name and
handed the stream to `libota.so` (`packetUpdateFullImageFromFd` dispatches only when `packetHeaderCheck` returned 0, 0x325634–0x32563c,
so magic and product id were accepted). `ota_isValidTypeHdr` accepted the TypeHdr, and the live upgrade run reported
`Software Upgrade Failed - cannot read partition table...` at `ota_flash_partition_get_table` with XGUI remaining running. The same
POST without a session cookie was reset by the server after 0.15 s.

**Level 2 — qemu-arm user mode (CRC-32 helper verification via `poc/ota_check.c`).** A freestanding ARM test program
(`poc/ota_check.c`, `poc/build_ota_check.sh`) was linked against the firmware's unmodified `/lib/libota.so` to invoke its exported
byte-order and CRC helpers (`ota_ntoh_TypeHdr`, `ota_CrcTypeHdr`, `ota_ntoh_BinHdr`, `ota_CrcBinHdr`, `ota_crc32_noinv`,
`ota_ntoh_uniTypeHdr`, `ota_Crc`, `ota_ntoh_uniPidHdr`) and replay the header and payload CRC comparisons on the test images
(`poc/run_l2.sh`: `bwrap --unshare-pid --dev-bind / / qemu-arm -L <rootfs> ota_check <image>`; transcript in
`poc/evidence/l2_qemu_user/transcript.txt`). On `t3_tampered_restamped.z`, every recomputed header and payload CRC matched the
values returned by the vendor `libota.so` routines and the program exited with status 0:

![image](image/4_emulation.png)

| Claim (static) | Observed result |
|---|---|
| Web upload needs a session; default `admin/admin` works | Login succeeded; upload without cookie was reset (full system) |
| XGUI header checks are magic + product id only | Modified image passed `packetHeaderCheck` and `ota_isValidTypeHdr` in the vendor process (full system) |
| Header integrity = CRC32 | `libota.so:ota_CrcBinHdr` (called from `ota_check`) mismatches the stale header CRC on `t2` (`0xd8cde72f` ≠ `0x2549628b`) and matches the recomputed `0xeb77c8e6` on `t3` (qemu-arm) |
| Payload integrity = CRC32 | `libota.so:ota_crc32_noinv` (called from `ota_check`) over the modified rootfs (`0x65558313`) and `/customer` (`0x1ce93915`) matches the restamped entry CRCs (qemu-arm) |

## References
- Firmware URL: https://download.fanvil.com/Firmware/Release/X4U/20260922/x4upro-fanvil-release-ff01-6903-2.12.26.4-krnlvUT2026-09-18-17.00.57.z
- Firmware ID: B15-17
- Evidence: `poc/` (scripts), `poc/evidence/l1_fullsystem_run3/` (QEMU argv, requests, responses, console), `poc/evidence/l2_qemu_user/`
  (qemu-arm transcript), `poc/evidence/shots/` (screenshot sources)

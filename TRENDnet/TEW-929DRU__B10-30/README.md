# TRENDnet TEW-929DRU — Firmware update chain has no signature verification: a CRC-32-only header lets an attacker-built image (persistent root backdoor) pass every vendor check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary: CWE-319 Cleartext Transmission of Sensitive Information) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `FW_TEW-929DRU_v1(1.0.0.15).zip` → `TEW-929DRU_v1.0.0.15.bin` (v1.0.0.15, 2025-07) |
| SHA-256 | zip `2fa160acd33b8e39ec0e61f60a3c87dd818b5430a7ff796c476aa38c9b0876fd`; `.bin` `feb238223c843414ecb428b6b68baa1a70edccd57bb481f917d76dd454c67ae9` |
| Vendor | TRENDnet |
| Firmware ID | B10-30 |
| Report date | 2026-12-29 |

## CVE Submission Summary

TRENDnet TEW-929DRU firmware v1.0.0.15 installs firmware without any cryptographic signature verification, relying only on a cleartext header magic, board ID, and CRC-32/MPEG-2 value plus fail-open FIT checks. An on-path attacker can substitute both the image and its expected MD5 delivered over plain HTTP during online upgrade, resulting in persistent root compromise once an administrator initiates the update. Unmodified vendor update binaries dynamically accepted a repacked backdoored rootfs under `qemu-aarch64`.

- **Affected Product & Firmware**: TRENDnet TEW-929DRU v1 (`FW_TEW-929DRU_v1(1.0.0.15).zip` / `TEW-929DRU_v1.0.0.15.bin`, v1.0.0.15, 2025-07).
- **Vulnerability Type & CWE**: CWE-347 Improper Verification of Cryptographic Signature (secondary CWE-319 Cleartext Transmission of Sensitive Information); CVSS 3.1: 7.5 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `um_handle_header remove image`, `sysupgrade -T` → `platform_check_image` (`lib/upgrade/platform.sh:438-505`), fail-open `dumpimage -c` `auth_image()` (`0x10878`), and plain-HTTP `um_online_upgrade`.
- **Attack Vector & Preconditions**: Network on-path/DNS interception of plain-HTTP firmware and `firmware-info.txt` MD5 downloads from `www.trendnet.com` (or control of the cloud update channel), plus an administrator using online upgrade (`UI:R`); web upload and CLI paths require admin/root.
- **Confirmed Impact**: Arbitrary persistent root code execution at every boot via a rebuilt `/etc/rc.local` in `ubi_rootfs`, full traffic interception/alteration, and potential replacement of `u-boot`/`sbl1` or device bricking.

## Summary

The TEW-929DRU (Qualcomm IPQ5018, aarch64, OpenWrt 15.05.1 based) never verifies a signature on firmware it
installs. Every update path (web upload, built-in "online upgrade", Hive cloud push, CLI `sysupgrade`) funnels
the image through the same chain, and that chain only checks a fixed magic string, the board id and a plain
CRC-32/MPEG-2 value stored in clear text in the first 18 bytes of the file. No key, certificate or vendor
secret is involved, so anyone can produce a valid update file. Because the online upgrade fetches both the image
and its "expected" MD5 over plain HTTP from `www.trendnet.com`, a network attacker who can intercept that traffic
(plus an administrator who uses the online upgrade) can install arbitrary firmware, including a rootfs that runs
attacker code as root at every boot. This was confirmed dynamically: a rebuilt rootfs with a backdoored
`/etc/rc.local`, repacked with stock tools, is accepted by the vendor `um_handle_header`, `sysupgrade -T`
(`platform_check_image`) and `dumpimage -c` under `qemu-aarch64`, exactly like the original image.

## Vulnerability Details

**Update file format.** 18 ASCII bytes `"UR_C"` + 6-char board id (`013501`) + 8 hex digits, followed by a
Flattened Image Tree (FIT, `d00dfeed`, 47,167,204 bytes) with 11 image nodes (`script`, `sbl1`, `mibib`,
`bootconfig` x2, `tz`, `devcfg`, `ddr`, `u-boot`, `ubi`, `wifi_fw`). All 11 `hash@1` nodes use `algo = crc32`
(plain CRC-32) and the FIT contains no `signature` node at all. The 8 digits are CRC-32/MPEG-2 (poly
0x04C11DB7, init 0xFFFFFFFF, no final XOR) of everything after byte 18; recomputing it for the vendor file gives
`156995de`, which is what the header contains (`poc/evidence/fit_inspect.txt`).

**Check 1-3 — `/usr/sbin/um_handle_header remove image <file>`** (aarch64, stripped) is the only code that looks at
vendor-specific data. It compares bytes 0-3 with `"UR_C"`, bytes 4-9 with the board id read from the ART partition
(`um_art r bid`, wildcards `ffffff`/`FFFFFF` accepted), computes the CRC of the payload and compares its hex
string with bytes 10-17 (magic comparison at `0x401170`, board id at `0x4011d0`, CRC call at `0x401268`, compare
at `0x4012b0`). If all three pass it deletes the 18-byte header in place; the result is handed to `sysupgrade`
as a bare FIT. The FIT `crc32` hash nodes use standard CRC-32, whereas the 18-byte header uses CRC-32/MPEG-2.
`um_handle_header` exits with status 0 even when rejecting an image, so callers must read `/tmp/image_result`;
a rejected image is deleted by `um_handle_header`.

![image](image/1.png)

![image](image/2.png)

**Check 4 — `sysupgrade -T` → `platform_check_image`** (`sbin/sysupgrade:128` sets
`sysupgrade_image_check="platform_check_image"`, `:187-197` runs it). The function (`lib/upgrade/platform.sh:438-505`)
only parses the FIT (`dumpimage -l`), requires a node named `ubi*` (and `ddr-<board>`), extracts the sections and
calls `dumpimage -c`. No signature, hash or vendor certificate is checked anywhere on the path.

![image](image/3.png)

**Check 5 — `dumpimage -c` is fail-open.** Its `auth_image()` (`0x10878`) first does `stat("/sys/sec_upgrade/sec_auth")`
(`0x10884 → 0xe428`); when that returns 0 it reads `/sys/devices/system/qfprom/qfprom0/authenticate`
(`0x108cc → 0xe3a0`); when that is also 0 it returns the saved `w19 = 0` ("authenticated") without any
cryptographic operation (`0x108c8 … 0x108b4`, `poc/evidence/dumpimage_auth_image.dis.txt`). On devices without
Qualcomm secure-boot fuses (the retail default; the fuse state cannot be read statically) this always succeeds —
and the vendor FIT carries no signature to verify. The signing code itself (`openssl x509 … -pubkey`,
`openssl dgst -sha256`, error strings at `0x1ba60`/`0x1ba88`) is only reachable behind those two lookups.

**Entry points reaching that chain.**
- Online upgrade (the attack path used for scoring): `/usr/sbin/um_online_upgrade` builds
  `http://%s/%s/%s` with `www.trendnet.com` / `autofw/TEW-929DRU/V1` / `firmware-info.txt` and downloads the image
  with `wget -o /tmp/onlinefw_result -O /tmp/firmware.img -c -t 0 %s &` — plain HTTP, port 80. The expected MD5 comes
  from the same HTTP info file and is only compared by the browser poll `action_get_newfw_result`
  (`usr/lib/lua/luci/controller/admin/system.lua:727-733`, result string "MD5 Error!"), so an on-path attacker
  replaces both.
- Web upload (admin session): `um_handle_header remove image /tmp/firmware.img` (`system.lua:226`) →
  `sysupgrade -T` (`:233`) → `/sbin/sysupgrade` (`:448`).
- Hive cloud push: `/sbin/agent_assist` `do_fw_upgrade` (`:1281-1346`): `wget` of a cloud-supplied URL, MD5 from the
  same message (`:1290`), version check commented out (`:1291-1299`), then the same chain (`:1300`, `:1320`, `:1337`).

Whatever passes is written to flash by `platform.sh:flash_section` (`ubi*` → UBI "rootfs", `u-boot*` → `0:APPSBL`,
`sbl1*` → `0:SBL1`, `:403-409`), i.e. an attacker image also replaces the bootloader.

## Proof of Concept

No key or secret is needed; only stock tools (`unsquashfs`, `mksquashfs`, `xz`) and ~200 lines of Python
(`poc/fit_tool.py`, `poc/forge_image.py`). `poc/reproduce.sh <TEW-929DRU_v1.0.0.15.bin>` runs all steps in ~65 s:

1. Unpack: FIT → `ubi` node → UBI volumes (`ubi_rootfs`, 252 LEBs) → SquashFS 4.0/xz.
2. Plant three lines in `/etc/rc.local` (run as root by `/etc/init.d/done` at the end of every boot):
   `id > /tmp/B10-30_POC_BACKDOOR_RAN; uname -a >> /tmp/B10-30_POC_BACKDOOR_RAN`.
3. Rebuild the SquashFS with `mksquashfs -comp xz -b 262144 -Xbcj arm` (31,885,980 bytes, fits the volume; the vendor
   kernel config has `CONFIG_SQUASHFS_XZ=y`, `CONFIG_XZ_DEC_BCJ=y`, `CONFIG_XZ_DEC_ARM=y`, see
   `poc/evidence/kernel_xz_config.txt`).
4. Write it back into the 252 LEBs of volume `ubi_rootfs`, refresh the FIT crc32 values and the 18-byte header:
   `UR_C01350165a4d89e` (same size as the vendor file, 47,167,222 bytes; SHA-256
   `3298e33ff07f7205ee0a557289058b88a862d5530481ae4c88c1d824b72d497f`).
5. A control copy keeps the forged payload but the vendor CRC digits `156995de`.

## Impact

An on-path network attacker (or anyone who can spoof `www.trendnet.com` for the router) who waits for the
administrator to use the online upgrade — or any attacker who already controls the cloud channel — installs
arbitrary firmware with full and persistent control of the router: code runs as root on every boot, all LAN/WAN
traffic can be intercepted or altered, and the unverified `u-boot`/`sbl1` sections allow replacing the bootloader
itself. A malformed (not intentionally crafted) image can brick the device since nothing validates the content.

## Suggested Remediation

1. Sign every release image (e.g. an RSA/ECDSA or Ed25519 signature over the FIT, or U-Boot verified boot with a
   key compiled into the bootloader) and make `sysupgrade`/`platform_check_image` reject unsigned or
   badly signed images before anything is written to flash.
2. Serve `firmware-info.txt` and the image over HTTPS only, pin the expected digest in the signature rather than in a
   plain-HTTP side file, and verify the digest on the device before flashing (not only in the browser poll).
3. Enforce secure boot (blow the Qualcomm fuses or make `dumpimage -c` fail-closed) so `u-boot`/`sbl1`/`tz` cannot be
   replaced from Linux, and remove the `ffffff`/`FFFFFF` board-id wildcard and the `-F` bypass from production builds.

## Emulation Verification

**User-mode QEMU (`qemu-aarch64` component emulation of the vendor update chain), aarch64, status: confirmed.**
The unmodified vendor `um_handle_header`, `sysupgrade`, `platform.sh` and `dumpimage` binaries were run in a
read-only bubblewrap jail (own pid/net/ipc/uts namespaces) built from the extracted rootfs: `/bin/busybox` is a
real ELF, and every other ELF is fronted by a static x86-64 trampoline (`poc/emu/xh.c`) that execs
`qemu-aarch64 -L / -0 <argv0>`. Only `um_art` (which reads the ART flash partition) is a stand-in printing
`0x013501`, and `/tmp/sysinfo/board_name` is set to `AP-MP03.5-C1_256M16_DDR3` as on the device (required by the
FIT `ddr` node check).

```
poc/reproduce.sh TEW-929DRU_v1.0.0.15.bin        # steps 1-5 + jail + the three cases below
bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts --uid 0 --gid 0 \
  --ro-bind <jail> / --dev /dev --tmpfs /tmp --bind <jail>/proc /proc --ro-bind <images> /images \
  -- /xh /bin/busybox sh /poc_case.sh <label> <image>     # poc/emu/jail_run.sh, poc/emu/poc_case.sh
```

| case | `um_handle_header remove image` | `sysupgrade -T` | `dumpimage -c` |
|---|---|---|---|
| vendor original | `crc = 156995de`, rc=0, header stripped | rc=0 (warnings only) | rc=0 |
| **forged, backdoored rootfs** | `crc = 65a4d89e`, rc=0, header stripped | **rc=0 — image check passed** | rc=0 |
| forged payload, vendor CRC digits | `CRC can't match!!`, `/tmp/image_result`=3, file deleted | rc=1 "not a valid FIT image" | rc=0 |

The transcripts of the vendor file and of the forged file are identical apart from the md5/header/CRC lines
(`poc/evidence/case_*.txt`), and the rebuilt SquashFS filesystem was read back successfully with `unsquashfs`.
The only barrier is the CRC in the header; the "authentication" in `dumpimage -c` prints two
`No such file or directory` messages (the two fuse-gated lookups fail) and still returns 0 — in the third case
it returns 0 even though the image file no longer exists. Because `um_handle_header` exits with status 0 even
when rejecting an image, the verdict is taken from its output and `/tmp/image_result`.

![image](image/4_emulation.png)

![image](image/5_emulation.png)

**Full-system QEMU (supporting evidence).** The vendor userland (`emulation_evidence/`) also boots on QEMU `virt`
aarch64 with a Debian 6.1 kernel: `procd` reaches "init complete", `uhttpd` listens on 192.168.10.1:80/443, and
`GET /` returns HTTP 200 while `GET /cgi-bin/luci` returns the 403 login form.

## References

- Firmware URL: https://downloads.trendnet.com/TEW-929DRU/firmware/FW_TEW-929DRU_v1(1.0.0.15).zip
- Firmware ID: B10-30 (TRENDnet TEW-929DRU, v1.0.0.15)
- PoC and captured output: `poc/` (`reproduce.sh`, `emu/`, `evidence/`); full-system boot log: `emulation_evidence/`

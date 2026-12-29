# Kiloview N40-Plus — Unauthenticated firmware upload via hard-coded API bypass leads to pre-verification root command injection

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); chained with CWE-94 (Code Injection) and CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | firmware-N40Plus-kiloview-1.20.0012.0316-20261109.bin (version 1.20.0012.0316, build "Mon Nov  9 16:00:59 CST 2026") |
| SHA-256 | 3c615ca5f485404224d763a5cbc0016051ba9ff8f106152b064dd237a31bc28c |
| Vendor | Kiloview |
| Firmware ID | B06-12 |
| Report date | 2026-12-28 |

## Summary

The firmware update chain of the Kiloview N40-Plus video encoder (web API -> update partition `p4` ->
initramfs `process-firmware`) allows a remote, unauthenticated attacker to execute arbitrary commands
as root on the device. The API gateway `/usr/share/web/api/access.lua` returns early for every `/api/*`
request that carries the hard-coded HTTP header `platform: this-is-made-by-kiloview-for-platform-login`,
so `POST /api/v1/firmware/upgrade` can be invoked without any session. The uploaded file is copied to the
update partition and the device reboots; on every boot the initramfs runs `/usr/bin/process-firmware` on
every regular file found there. `process-firmware` `source`s the firmware's plaintext header (attacker
controlled shell text) at line 91, *before* the only integrity check (`kilofirm --sign`, lines 112 / 175)
is reached. The attacker model is anyone able to reach the device's HTTP management interface on TCP/80;
no credentials and no user interaction are required (the device reboots by itself).

## Vulnerability Details

### Firmware layout (verified, read-only)

The image starts with a 374-byte (0x176) plaintext header delimited by
`#>>BEGIN-FIRMWARE-CHECK<<` / `#>>END-FIRMWARE-CHECK<<`, followed by a 166,041,600-byte payload. The
payload is a `ustar` archive (`rootfs.tar.gz`, `rootfs.checksum`, `boot.tar.gz`, `boot.checksum`,
`update.sh`) obfuscated with a 256-byte periodic XOR keystream, which is directly recoverable from the
zero padding at the end of the archive. `boot.tar.gz` contains `rootfs.cpio.gz.u-boot` (u-boot legacy
image `kiloview-initramfs`), whose initramfs holds the update logic: `/init`, `/usr/bin/process-firmware`
(228-line POSIX shell script) and `/usr/bin/kilofirm` (10,200-byte ARM EABI5 PIE, stripped).

![image](image/5.png)

### 1. Unauthenticated entry point (CWE-306)

`/usr/local/openresty/nginx/conf/nginx.conf:100-108` routes `^/api/(?:v1/)?(.+)/(.*?)(?:\.json)?$`
through `access_by_lua_file /usr/share/web/api/access.lua` and then
`content_by_lua_file /usr/share/web/api/api_common.lua`; the server listens on port 80 on all interfaces
(`nginx.conf:35`) and no `auth_basic` is configured. `access.lua:7-12` is a small whitelist (version
query, login, ...). Immediately after it, `access.lua:14-17` reads the `platform` request header and
returns — i.e. skips all authentication — when its value is the hard-coded string
`this-is-made-by-kiloview-for-platform-login`. The session check (`modules.users.check_session`) is only
reached at `access.lua:42-48`.

![image](image/3.png)

`api_common.lua:86` dispatches `module.APIS[method_name]` with no further authorization, so
`firmware/upgrade` reaches `API_upgrade` (`api_firmware.lua:219-244`). `API_upgrade` stores the
multipart upload as `/tmp/<name>` (`:174`), calls the `systemctrl` RPC `ProcessFirmware` (`:232`) and
then `Reboot(2)` (`:240`). `sysctrl_base.lua:23-40` forwards to
`/usr/share/lua/5.3/system/upgradeProc.lua:3-30`, which only compares the header's `PRODUCT` / `OEM` /
`ALLOW_OEM` values (all attacker-settable) with `/boot/PRODUCT` and `/boot/OEM` before running
`/bin/cp <file> /media/sd-mmcblk0p4` (`:25`).

![image](image/4.png)

### 2. Boot-time processing of every file on the update partition

`init:306-374` (`do_web_update`) mounts `/dev/mmcblk0p4`; `init:81-146` (`do_update`) iterates over every
regular file in that directory (skipping only symlinks, `.label` and `lost+found`) and runs
`/usr/bin/process-firmware "$firmware"` (`init:121`) as root in the initramfs. The same handler is used
for the USB/SD factory-recovery path (`init:183-228`, `init:273-296`), so all update entry points
(web, Kilolink remote upgrade, factory disk) converge on `process-firmware`.

### 3. Pre-verification code injection (CWE-94 / CWE-78)

`process-firmware` validates only that the first line equals `#>>BEGIN-FIRMWARE-CHECK<<` (`:56-61`) and
that an `#>>END-FIRMWARE-CHECK<<` line exists (`:63-72`), then executes the header as shell code:

```sh
head -n $check_line "$firmware" > /tmp/.firmware_header      # process-firmware:90
source /tmp/.firmware_header                                 # process-firmware:91
```

Every line between the two markers is evaluated by `/bin/sh` (the `#>>...<<` lines are comments), with
root privileges, before `KILOFIRM` / `PRODUCT` / `CHA` / `SIGN` are even checked for emptiness (`:97-105`).

![image](image/1.png)

The only integrity check — `tail -n+$check_line "$firmware" | kilofirm --match="$KILOFIRM" --sign`
compared with the header's `SIGN`, `exit 1` on mismatch — runs afterwards (`:112-121` for group
firmware, `:175-184` for single firmware). A crafted file therefore gets its injected commands executed
even though the signature check subsequently fails and the file is deleted.

![image](image/2.png)

### 4. The integrity check does not restore trust (CWE-347)

Even if the header were parsed safely, the "signature" is not a security boundary:

- `kilofirm` links only against libc (`fopen`, `fread`, `getopt_long`, `memcpy`, ...; no OpenSSL /
  libcrypto, no RSA / ECDSA). Its usage text exposes `--match=<kilofirm-version-flag>`,
  `--sign[=<check-sign>]` and `--cha=<challenge-code>` — `--sign` accepts **no key material**.
- `SIGN` is a 32-hex digest. The hash routine builds the MD5 initialisation vector
  `0x67452301 / 0xefcdab89 / 0x98badcfe / 0x10325476` with `movw`/`movt` pairs at `0x8d6`-`0x8fa`, and the
  MD5 per-round shift table (7,12,17,22 / 5,9,14,20 / 4,11,16,23 / 6,10,15,21) sits at `.data 0x12158`.
  A byte-wise XOR loop at `0x950`-`0x980` uses a 256-byte constant table in `.data` (pointer literal
  resolves to `0x12054`, random bytes at `0x12058`-`0x12157`). The key material is thus shipped inside
  the publicly downloadable image.
- The decryption challenge `CHA=da6b65bef7fb2db742800cedf407f81b` is stored in the plaintext header of
  the very file it protects (offset `0xE8`), and the payload cipher is the 256-byte repeating XOR
  keystream shown above.
- The secondary per-file MD5 check in `update.sh:273-317` (`verify_update_file`) is fail-open: if
  `rootfs.checksum` / `boot.checksum` / `extra.checksum` is absent it only warns and continues
  (`:283-287`, `:298-302`, `:313-317`). `check_product_info` (`update.sh:853-936`) reads the installed
  `VERSION` (`:867-870`) but never compares it, so there is no anti-rollback protection.

## Proof of Concept

Static / derived PoC — nothing was executed against a device or network. `poc/build_header.py` builds
the crafted file (the injected command only creates a marker file):

```
#>>BEGIN-FIRMWARE-CHECK<<
KILOFIRM="wukong"
FIRMTYPE="firmware"
PRODUCT="N40Plus"
OEM="kiloview"
ALLOW_OEM="kiloview"
touch /tmp/pwned
CHA="00000000000000000000000000000000"
SIGN="00000000000000000000000000000000"
#>>END-FIRMWARE-CHECK<<
<arbitrary payload bytes>
```

1. `python3 poc/build_header.py crafted.bin`
2. Upload without credentials (any multipart field name is accepted):
   `curl -H 'platform: this-is-made-by-kiloview-for-platform-login' -F 'file=@crafted.bin' http://<device>/api/v1/firmware/upgrade`
3. `upgradeProc.lua:24-25` accepts the header (`PRODUCT`/`OEM` match) and copies the file to
   `/media/sd-mmcblk0p4`; `api_firmware.lua:240` reboots the device.
4. On boot `init:121` runs `process-firmware`, whose line 91 sources the header: `touch /tmp/pwned`
   executes as root in the initramfs. Only afterwards does `process-firmware:175-184` reject the bogus
   `SIGN` and delete the file. Because the injected code runs with full privileges, it can mount the
   root partition and persist (e.g. modify `/etc/shadow` or a start-up script) before the check fails.

## Emulation Verification

Dynamic verification on the Tsinghua server with **Level 1 - full-system QEMU** (`qemu-system-arm -M
xilinx-zynq-a9`). The whole chain ran on the unmodified firmware stack: vendor kernel
`Linux-5.4.0-xilinx-v2020.1` (zImage = payload of the `uImage` in `boot.tar.gz`), vendor initramfs
(`kiloview-initramfs`; newc cpio sha256 `e1abbb21085610eed256e6b968e9a73cd92240b4d4333db631eedf813e329d00`)
and vendor root filesystem, built into an 8 GiB eMMC image with the partition layout of `update.sh`
(`boot:p,1,512M root:p,2,2G data:p,3,2G extra:p,4,-`). Target: Kiloview N40-Plus, Xilinx Zynq-7000, ARMv7
(Cortex-A9, 32-bit little-endian), OpenResty/1.21.4.1. The VM had no network access apart from a host port
forwarding to 127.0.0.1; no real device was touched.

Emulation adaptations (no vendor file modified): a second, tiny cpio archive is appended to the vendor
initramfs that only adds `/emu-init`. It pins the two recovery-button GPIOs (952, 986) to their idle level,
because QEMU's Zynq GPIO model reads 0 ("pressed") and the vendor `/init` would otherwise open the recovery
menu, and then `exec`s the unmodified vendor `/init` (`rdinit=/emu-init` appended to the vendor boot
arguments). QEMU cannot load the FPGA bit stream (`fpga_manager: Timeout waiting for PCFG_INIT`), which
does not affect the update chain.

Commands actually run (`$W` = scratch directory `report_dir/_work/`, removed after the run; absolute paths
and curl time-out options abbreviated):

```sh
qemu-system-arm -M xilinx-zynq-a9 -m 1024 -smp 1 \
  -kernel $W/ext/zImage -initrd $W/build/initramfs_emu.cpio.gz -dtb $W/ext/boot/system.dtb \
  -append 'console=ttyPS0,115200 earlyprintk uio_pdrv_genirq.of_id=generic-uio root=/dev/ram0 rw cma=400M rdinit=/emu-init' \
  -drive file=$W/run/evidence/overlay.qcow2,if=sd,format=qcow2 \
  -nic user,model=cadence_gem,hostfwd=tcp:127.0.0.1:38281-:80 -display none -serial null -serial file:console.log
# on the host, against the emulated device - no cookie, token or login in any of the three requests:
curl -sS -v -X POST http://127.0.0.1:38281/api/v1/firmware/upgrade                                              # (a) control
curl -sS -v -X POST -H 'platform: this-is-made-by-kiloview-for-platform-login' http://127.0.0.1:38281/api/v1/firmware/upgrade
curl -sS -v -H 'platform: this-is-made-by-kiloview-for-platform-login' -F 'file=@B06-12-poc.bin' http://127.0.0.1:38281/api/v1/firmware/upgrade
```

`B06-12-poc.bin` (built by `poc/build_poc_emulation.py`; 5184 bytes, md5 `f27e5da7a20dcd1367de08232e123c4f`)
is the header of the PoC above with `PRODUCT="N40Plus"` / `OEM="kiloview"` (so `upgradeProc.lua` accepts it),
an all-zero `SIGN` and 4096 bytes of filler; in place of `touch /tmp/pwned` it carries five harmless lines
that write a marker to the serial console, create `/tmp/pwned` and drop `/INJECTED_MARKER.txt` on the root
partition.

Observed (real captured output):

1. **Unauthenticated entry point (CWE-306) - confirmed.** Without the header the upgrade request is stopped by
   the session check (`{"result":"error","msg":"Invalid token"}`). With the header the same request is
   dispatched to the upgrade handler (`"reason":"api:execute","module":"firmware","method":"upgrade"`), and the
   PoC upload is answered with `HTTP/1.1 200 OK` / `{"result":"ok"}`.
2. **Automatic reboot and processing of the update partition - confirmed.** Right after the response the
   device reboots by itself (`INIT: Switching to runlevel: 6` ... `Rebooting... reboot: Restarting system`).
   On the next boot the vendor initramfs logs `Found 1 regular file(s) to process in /media/sd-mmcblk0p4` and
   `[1/1] Processing: B06-12-poc.bin`: the upload had been copied to partition `p4` under its upload name.
3. **Pre-verification root command injection (CWE-94) - confirmed.** The serial console shows the five
   `[B06-12-PoC]` lines between `starting process-firmware ...` (08:00:38) and `WARN: process-firmware
   'B06-12-poc.bin' failed with exit code 1` (08:00:42): the injected code runs inside
   `/usr/bin/process-firmware` with `uid=0`, parent `init` (PID 1), i.e. as root in the initramfs. The
   vendor's own log file (`/media/sd-mmcblk0p3/update-logs/precheck_B06-12-poc.bin_19700101-080037-239412.log`,
   read back from the disk with `debugfs` after the run) then records `sign check: expect
   '00000000000000000000000000000000', got 'a0f5514ed05a2d5261388c493681cd79'` and `sign check FAILED`: the
   commands had already been executed when the only integrity check ran.
4. **Persistence despite the failed check - confirmed.** The same log shows `size=5184
   md5=f27e5da7a20dcd1367de08232e123c4f` for the processed file (identical to the uploaded PoC) and the file
   is deleted from `p4` (only `lost+found` remains), but `/INJECTED_MARKER.txt` (0644 root:root, 91 bytes)
   is present on the root filesystem and the device boots normally (`GET /` -> `200 OK` again).

![image](image/6_emulation.png)

![image](image/7_emulation.png)

Comparison with the static findings:

- **Consistent:** sections 1-3 (hard-coded header bypass, boot-time processing of every file on `p4`, `source`
  of the header before `kilofirm --sign`) and the Impact statement (root code execution and persistence
  without a valid signature).
- **Refined by the dynamic run:** (i) for a request that carries no token at all, `check_session` did abort
  the request in the access phase (`Invalid token`, upgrade handler not reached), so the hard-coded header is
  required for the unauthenticated path; the speculative observation (ii) of the Verification notes ("a
  failed `check_session` does not abort the request") was **not** confirmed for this case. (ii) The rendered
  `nginx.conf` listens on 443 (TLS) in the same `server` block as 80, so the API is also reachable over
  HTTPS. (iii) `kilofirm --sign` returned the same value (`a0f5514ed05a2d5261388c493681cd79`) for a second
  crafted file with a different header (1153 instead of 1088 bytes) but identical filler bytes, which
  suggests that the digest does not cover the header text; this was not investigated further.
- **Limitations:** guest timestamps come from the VM clock (1970 after the reboot); the `rootfs=none` field
  in one probe line is an empty result of the probe's own `awk` expression under BusyBox, not vendor output.
  A VM booted from the freshly built factory-state image did not open TCP/80 (OpenResty master process
  without worker) during an 11-minute observation (`GET /` was never answered); the cause was not
  investigated. The evidence run therefore
  starts from that disk after the first boot had completed, which corresponds to a device that has been
  powered on once. The ten web/update files involved (`access.lua`, `api_common.lua`, `api_firmware.lua`,
  `api_users.lua`, `api_modules.lua`, `nginx.conf.default`, `nginx`, `upgradeProc.lua`, `sysctrl_base.lua`,
  `webserver`) were read back from the disk that ran and are md5-identical to `rootfs.tar.gz`.

## Impact

A network attacker with access to the web management port obtains arbitrary root command execution in
the initramfs on the next boot, i.e. complete compromise of the device (confidentiality, integrity and
availability of the whole system): persistent backdoors in the root filesystem, interception or
manipulation of the video / audio streams, credential theft, use of the encoder as a pivot into the
network. No valid firmware signature is needed because the injected code runs before verification.

CVSS 3.1: AV:N (HTTP management interface), AC:L, PR:N (hard-coded header bypass), UI:N (automatic
reboot), S:U (the vulnerable web/API stack and the impacted OS are the same security authority),
C:H / I:H / A:H -> 9.8.

## Suggested Remediation

1. Remove the hard-coded `platform` header bypass (`access.lua:14-17`) and require a valid, authenticated
   session for `firmware/upgrade` (and every other state-changing API); if a machine-to-machine channel
   is needed, use per-device credentials with a proper authentication protocol.
2. Never `source` the firmware header. Parse it as data with a strict `KEY="value"` allow-list parser,
   and verify the signature over the complete file (header included) *before* any parsing or
   decryption; fail closed (delete the file, abort) on mismatch.
3. Replace the MD5-variant digest with an asymmetric signature (RSA-3072 / ECDSA P-256 / Ed25519) whose
   public key is stored in read-only boot storage, add anti-rollback (`update.sh:867-870` reads the
   installed version but never compares it) and make `verify_update_file` fail closed when a
   `.checksum` file is missing.

## Verification notes

All evidence was re-derived from the firmware image itself (read-only, static analysis only):

- SHA-256 of the image matches the queue entry; `md5(payload @0x176..EOF)` equals the header `CHECKSUM`
  (`7ff5f5b375d1cca489f100bb19e3e5c4`); the recovered keystream decrypts the payload into a valid
  `ustar` archive (5 members); `boot.tar.gz` -> `rootfs.cpio.gz.u-boot` -> gzip -> newc cpio yields
  `process-firmware` (228 lines), `kilofirm` (10,200 bytes) and `init`; `rootfs.tar.gz` yields
  `access.lua`, `nginx.conf`, `api_common.lua`, `api_firmware.lua`, `sysctrl_base.lua`,
  `upgradeProc.lua` and `update.sh` (1,335 lines).
- Corrections to the earlier internal analysis of this firmware: (a) the magic-header bypass is at
  `access.lua:14-17`, not `12-14` (the whitelist is `7-12`); (b) the initramfs contains 1,304 cpio
  members, not 766; (c) `do_update` is `init:81-146` and `do_web_update` is `init:306-374`; (d) the
  `kilofirm` key-table pointer resolves to `.data 0x12054` (random bytes at `0x12058`-`0x12157`).
  All other line references (`process-firmware:56-100, 91, 112, 122, 175, 185`; `nginx.conf:100-106`;
  `api_firmware.lua:219-244`; `update.sh:273-317`, `853+`) were confirmed as stated.
- Limitations: no disassembler (capstone) is available on the analysis host, so the `kilofirm` findings
  come from ELF section/import inspection, string extraction and manual decoding of the `movw`/`movt`
  constants and the table pointer; the exact `--sign` transformation was not reproduced offline (ten
  XOR+salt+MD5 variants over the payload and the decrypted archive did not yield the header `SIGN`).
  This does not affect the finding: `--sign` takes no key and the tool ships with the image.
- Two additional observations, not dynamically verified: (i) the multipart file name is used unsanitised
  to build `/tmp/<name>` (`api_firmware.lua:155-157, 174`), allowing path traversal on write; (ii) on
  session failure `check_session` only calls `ngx.say()` and returns (`api_users.lua:126-134`,
  `access.lua:42-48`), which in `access_by_lua` does not abort the request, so the content phase
  (`api_common.lua:86`) would still run the method. The `platform` header bypass is independent of both.

## References

- Firmware URL: https://firmware.kiloview.com/d/Kiloview/N40-Plus/firmware-N40Plus-kiloview-1.20.0012.0316-20261109.bin
- Firmware ID: B06-12

# Milesight 4K/H.265 Series NVR (MS-Nxxxx-NxE) — Firmware update images are accepted with nothing but an unkeyed CRC32 (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (web-upload path; see Impact for the cloud/P2P paths) |
| Affected firmware | `MSFImage_78.9.0.19-r9.zip` → `MSFImage_78.9.0.19-r9` (header version `9.0.19-r9`, build `2026-03-09 14:34:47`) |
| SHA-256 | zip `f05f956ea5bbf9a0e3c5334aa8da9622c6dd57433b5c6f8bb3dfd9500746f099`, image `cbd52cb6a5cae08b8e67d222fc7d9985c99f452986adebe58996963d62fa79a3` |
| Vendor | Milesight |
| Firmware ID | B03-25 |
| Report date | 2026-12-29 |

## Summary
The Milesight NVR update container ("MSF image") carries six partitions (U-Boot, kernel, rootfs, updater
copy, logo) and **no signature of any kind**. The device-side installer `/opt/app/bin/update` (aarch64)
"verifies" an image by recomputing a plain CRC-32 over each partition and comparing it with the value stored
in the unsigned header (`UPFW_verify`). An attacker who can deliver an image to any of the update entry
points (authenticated web upload, Milesight cloud online upgrade, P2P/APP remote upgrade) therefore installs
arbitrary code — bootloader, kernel and rootfs — simply by restamping the CRC32 values. This was confirmed
dynamically: under qemu-aarch64 the unmodified vendor updater rejected an image with a stale CRC, but
accepted an image whose kernel, updater and rootfs had been modified, wrote the forged kernel to the eMMC
kernel partition stand-in and unpacked the forged rootfs (with an injected init script) onto the filesystem
partition.

## Vulnerability Details

### 1. Container format — CRC32 per partition, nothing else
`MSFImage_78.9.0.19-r9` (64,735,232 bytes) starts with a 0x800-byte index area of 0x50-byte records
(`u32 offset@+0, size@+4, ver@+8, flag@+0x10, date@+0x14, char name[8]@+0x18, u32 crc32@+0x4c`), followed by
the raw partitions. Offset 0x230 holds the plaintext build date and version. There is no signature block,
key, certificate or keyed digest anywhere in the file.

| # | name | offset | size | content | CRC32 (header = recomputed) |
|---|---|---|---|---|---|
| 0 | bld | 0x000800 | 0x131800 | Novatek NT98633 U-Boot | 0xafd16451 |
| 1 | ker | 0x132000 | 0x328000 | uImage "Linux-4.19.148" (LZMA, header/data CRC32 only) | 0xa362bd04 |
| 2 | fs | 0x45a000 | 0x37bf800 | gzip(tar) rootfs, aarch64/glibc 2.30, 2461 members | 0x40971b88 |
| 3 | cmd | 0x3c19800 | 0x16800 | byte-identical copy of `/opt/app/bin/update` + 976 bytes 0xFF | 0x29c822c7 |
| 4 | jpg | 0x3c30000 | 0x5b000 | boot logo | 0x9ea56cbb |
| 5 | bld2 | 0x3c8b000 | 0x131800 | backup copy of bld | 0xafd16451 |

![image](image/1.png)

### 2. Device-side check: `UPFW_verify` is an unkeyed CRC32
`/opt/app/bin/update` (91,184 bytes, sha256 `4adb6236…eac0771`, dynamically linked, UPFW_* symbols kept):

* `UPFW_verify` @ `0x406b18`: `open(path)`, size > 0x7ff, `read()` the 0x800 header, then for `i = 0..6`:
  `lseek(fd, rec.offset)`, read the partition in 0x400-byte chunks, `crc = crc32(crc, buf, n)` (`crc32` @
  `0x40bf18`, zlib polynomial) and compare the 32-bit result with `rec.crc32` (helper `0x405d2c`, called at
  `0x40708c`). Mismatch → `check_img_crc <name> failed`, return -1; otherwise `return 0` @ `0x407104`.
  Nothing else is validated.
* `UPFW_run_update` @ `0x407900` calls `UPFW_verify` @ `0x4079d8` ("Verify image %s"); a failure returns
  -2 ("Verify update firmware faild!") before anything is written. A CRC match leads straight to the write
  loop: `nand_flash_write_file` @ `0x40a314` (re-opens the image **by path**, `lseek(rec.offset)`,
  `read(rec.size)`, `write()` to `/dev/mmcblk1pN`, read-back compare) and `nand_flash_write_fs_file` @
  `0x40a664` (`/tmp/ext4fs.tar.tgz` → `mkfs.ext4 -F` → `mount -t ext4 … /mnt/nand4` → `tar -xzf` → `rm -f`).
* `UPFW_version_check` @ `0x4076ac` ("do not support update < 9.x.12", "platform dismatch !") also reads only
  unsigned header fields: the version triple comes from the fs record dword @+8 (`0x4e090013` → 9.0.19) and
  the platform byte from the bld/bld2 record dwords.

![image](image/2.png)

### 3. No cryptography on the update path
`readelf -d` lists only `libc.so.6`/`ld-linux-aarch64.so.1`; the binary contains no RSA/ECDSA/X.509/OpenSSL
string; the bundled MD5 implementation (`md5` @ `0x4035e0`) has **no caller** in the whole `.text`
(12,454 instructions decoded); `UPFW_verify` has exactly three call sites (`UPFW_creat_download_img`,
`UPFW_creat_online_img`, `UPFW_run_update`). The kernel is a legacy uImage (CRC32 only). The RSA material in
`mscore` (`ms.pem`, `AuthKey_*.p8`) belongs to licensing/cloud TLS, not to image validation.

![image](image/3.png)

### 4. Entry points (all funnel into the same CRC-only installer)
1. **Web upload** (HTTP Digest/Basic authenticated, boa): boa (`/dev/shm/updateFM.bin` @ `0xe7ea8`,
   `set.system.nvr_upgrade`) → CGI `/opt/app/www/cgi-bin/main`: `on_upgrade_system`, writes
   `/dev/shm/updateFM.bin` (string line 2589 / `0x8b5a0`), then `system("chmod 777 %s")` (line 2634 / `0x8b908`).
2. **Cloud online upgrade** and **P2P/APP remote upgrade**: `mscore` (`curl_get_online_upgrade_image`,
   `on_system_upgrade`, `demotion_limit`) stages the same file and runs `msupdate %d` (string line 11225).
3. `msupdate` (`file size[%ld] less than 102400`) → `system("/opt/app/bin/update -u /dev/shm/updateFM.bin")`.

Related weaknesses (not required for exploitation): the verifier/installer itself ships inside the unsigned
image (`cmd`); the staging file is world-writable and is re-read by path after verification (TOCTOU window
between `UPFW_verify` and the write loop); the write offsets/sizes are attacker-controlled header fields; the
rootfs is unpacked with `tar -xzf` and never checked again.

## Proof of Concept
Tools (Python stdlib only): `poc/msf_tool.py` (`info` / `unpack` / `rootfs` / `restamp`), `poc/forge_poc.py`,
`poc/xref_update.py`, emulator harness `poc/emu/`.

```sh
python3 poc/msf_tool.py info MSFImage_78.9.0.19-r9          # all 6 CRC32 values reproduce with zlib.crc32
python3 poc/forge_poc.py MSFImage_78.9.0.19-r9 <out>/pocimg # builds two images from the vendor file (read-only)
```

| Image | Modification | CRC32 in header |
|---|---|---|
| `tampered-norestamp.bin` (64,735,232 B, sha256 `6147de0c…be2133`) | `cmd`: banner string replaced by `PWNED-B03-25 forged cmd ELF`; header left stale | cmd `0x29c822c7` ≠ `0xe173c3b9` |
| `forged-crc-only.bin` (64,686,080 B, sha256 `67186f19…6439e3`) | `cmd` as above; `ker`: uImage name → `Linux-4.19.148-PWNED-B03-25` (header CRC recomputed); `fs`: tar gains `etc_Model/etc_EMMC_EVB/init.d/S99pwned` (0755, root; runs from `rcS` on every boot), re-gzipped, later offsets/sizes rewritten | all six restamped with zlib.crc32 (`ker` `0x7eac166e`, `fs` `0xe00d3093`, `cmd` `0xe173c3b9`) |

Restamping needs no secret: `struct.pack_into("<I", image, 0x50*i + 0x4c, zlib.crc32(blob))`. Full logs of the
runs below are in `poc/emu/output/`.

## Emulation Verification
* **Level 1 (full-system QEMU, earlier pass, `emulation_evidence/`)**: the rootfs is aarch64 (Novatek
  NT98633), beyond `emu_boot_probe.py` (`UnsupportedArch`). A QEMU `virt` boot with the vendor kernel prints
  nothing; with an Alpine 6.12 `virt` kernel and the vendor rootfs as initramfs the system reaches the BusyBox
  console and the vendor `boa` serves its static pages (HTTP 200), but `mscore` dies in hardware initialisation
  (I²C/`/dev/nvtmem0`), so the web/online upgrade entry points cannot be driven end-to-end.
* **Level 2 (qemu-user, this report)** — the unmodified vendor updater itself:

```sh
bash poc/emu/run_emulation.sh <rootfs> <work_dir> MSFImage_78.9.0.19-r9
# -> unshare -Urmn --kill-child python3 poc/emu/jail_exec.py <jailed rootfs> -- \
#       /tmp/qemu-aarch64 -L / /bin/busybox sh /lab/case.sh <image>       # runs: /opt/app/bin/update -u /lab/<image>
```
  The jail (`poc/emu/make_jail.sh`) supplies stand-ins only: `/dev/mmcblk1p2` = U-Boot environment
  (2 × 256 KiB, CRC32), `/dev/mmcblk1pN` = plain files, a `/proc/partitions` listing, an exec trampoline for the
  `system()`/`popen()` calls of the updater, and no-op `mkfs.ext4` / tmpfs-for-ext4 `mount` stand-ins (an
  unprivileged user namespace cannot format or mount ext4). `/opt/app/bin/update` is not patched.

| Case (`update -u`) | Observed output of the vendor updater | Result |
|---|---|---|
| R1 genuine `MSFImage_78.9.0.19-r9` | `Verify image …` → `Update ker2 partition: dev = /dev/mmcblk1p5`, `Update fs2 partition: dev = /dev/mmcblk1p7`, `Update … dev = /dev/mmcblk1p3` | reference; `/dev/mmcblk1p5` sha256 `a66460dd…` = vendor `ker` partition |
| R2 `tampered-norestamp.bin` | `check_img_crc cmd failed`, `Verify update firmware faild!` | rejected, nothing written (all stand-ins stay 0 bytes) |
| R3 `forged-crc-only.bin` | `Verify image /lab/forged-crc-only.bin` → `bld/ker/fs/cmd/jpg/bld2` all pass → `Update ker2 partition: dev = /dev/mmcblk1p5`, `Update fs2 partition: dev = /dev/mmcblk1p7`, `dev = /dev/mmcblk1p3` | **accepted and flashed**: `/dev/mmcblk1p5` = 3,309,568 B, uImage name `Linux-4.19.148-PWNED-B03-25` (sha256 `8f4ea3ad…`); `/mnt/nand4/etc_Model/etc_EMMC_EVB/init.d/S99pwned` present (0755 root) |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Limits of the emulation, stated plainly: the updater's process exit status is always 0 (accept/reject is only
visible in its output); after the kernel, filesystem and logo partitions both the genuine and the forged run
end with `nand_flash_write_file unkown parttition faild!` / `update faild!` (its cause was not investigated; it
is independent of the image content) — the forged image is treated exactly like the vendor image up to that
point; `bld`/`bld2` were not selected for writing in this environment; the web, online
and P2P delivery paths and a reboot into the forged firmware were not exercised; whether production units have
OTP secure boot enabled is unknown (`bld` contains Novatek RSA strings, but the Linux updater performs no
signature check itself).

## Impact
An attacker who can supply an update image gains persistent, full control of the NVR: arbitrary bootloader,
kernel and rootfs run as root after the reboot that `mscore` schedules (`reboot -d 30 &`). This compromises all
connected cameras/streams (confidentiality), recording and alarm integrity, and availability, and turns the NVR
into a foothold on the LAN. Preconditions per path: the web upload needs administrator credentials
(`AV:N/AC:L/PR:H` → 7.2); the cloud/P2P upgrade paths need no device credentials but require control of the
vendor delivery channel or an on-path position (`PR:N/AC:H` → 6.6), which was not verified here. The
"version ≥ 9.x.12" and anti-downgrade gates are policy checks on unsigned fields and do not constrain an
attacker.

## Suggested Remediation
1. Sign the MSF image (e.g. an Ed25519/RSA-PSS signature over a digest of the header and all partitions) and
   verify it in `update` against a vendor public key that is stored outside the updatable partitions (U-Boot
   env/redundant OTP or the bootloader), refusing to write anything on failure — CRC32 stays only as a
   transport-integrity check.
2. Enable the verified/secure boot chain of the NT98633 platform (U-Boot `msauth`/RSA, OTP fuses) so that
   `bld`, `ker` and `fs` are authenticated at boot time as a second layer.
3. Stop staging the image world-writable and re-reading it by path after verification: stage with mode 0600,
   verify and write from the same file descriptor (or a digest-pinned buffer), and re-verify the unpacked
   rootfs.

## Verification notes
Re-verified against the real firmware (read-only): ZIP/image SHA-256, the six partition offsets/sizes/CRC32s
(all reproduce with `zlib.crc32`), the header layout and the plaintext date/version at 0x230; `UPFW_verify`
@0x406b18 (CRC32 loop `cmp w0,#6`, `crc32` @0x40703c, compare @0x40708c), `UPFW_run_update` @0x407900,
`UPFW_version_check` @0x4076ac, `UPFW_analysis_img` @0x407338, `nand_flash_write_file` @0x40a314,
`nand_flash_write_fs_file` @0x40a664; `NEEDED` libc only; `md5` without callers (full `.text` scan);
`chmod 777 %s` (CGI `main` line 2634) and `/dev/shm/updateFM.bin` (line 2589); `msupdate %d` (mscore line
11225). The original analysis (verdict `NO_VERIFY`) is confirmed. Refinements: (1) the `cmd` partition is not
merely "same-origin" — it is byte-identical to `/opt/app/bin/update` followed by 976 bytes of 0xFF padding;
(2) the version/platform gate also relies on unsigned header dwords, not only on the string at 0x250 (the
`mscore` `demotion_limit` use of 0x230/0x250 was confirmed by strings only); (3) `update -a` ("analysis")
extracts all partitions to `/dev/shm/*.bin` with `chmod 777` **without** calling `UPFW_verify`; (4) the
updater always exits with status 0; (5) no `cve_note` existed for this ID, the CVSS vector was computed here.
No emulation evidence existed for the update chain before this report (the earlier full-system pass only
reached static web pages).

## References
- Firmware URL: https://resource.milesight.com/milesight/security/firmware/MSFImage_78.9.0.19-r9.zip
- Firmware ID: B03-25
- Files: `opt/app/bin/update`, `opt/app/bin/msupdate`, `opt/app/bin/mscore`, `opt/app/bin/boa`,
  `opt/app/www/cgi-bin/main`, `etc/init.d/rcS`, `etc/inittab`
- Emulation evidence of the earlier full-system pass: `emulation_evidence/README_run.md`

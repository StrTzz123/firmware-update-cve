# Fanvil i62 — Firmware update chain never verifies a signature (CRC32 only): the unauthenticated maintenance CGI hands attacker-built images to libota, which programs them into the A/B bank

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); related: CWE-306 (Missing Authentication for Critical Function), CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` — unauthenticated maintenance-mode CGI, `AC:H` for the maintenance-mode precondition; with a Web-UI administrator account 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `I62-fanvil-3941-full-V0.2.2-2.12.56-2524-D0.29.0-T2026-11-03-09.23.11.z` (V0.2.2-2.12.56-2524-D0.29.0, built 2026-11-03; SigmaStar SoC, Linux 4.9.84, ARMv7 hard-float, uClibc 1.0.26) |
| SHA-256 | `5f5353e6836ef906aac36cb3118f4f4e5f33a5c97f11714c287da5424d41179e` |
| Vendor | Fanvil |
| Firmware ID | B16-15 |
| Report date | 2026-12-29 (CST) |

## Summary
Firmware V0.2.2-2.12.56-2524-D0.29.0 of the Fanvil i62 door phone never verifies a signature on firmware images. Every update
path (Web UI, TR-069/FDPS provisioning, the maintenance CGI) ends in `/lib/libota.so`, whose only integrity checks are a fixed
magic and plain CRC-32 values stored inside the image itself. In the device's maintenance mode, `BusyBox httpd` serves
`/cgi-bin/ota-upgrade-cgi` without any authentication and streams the uploaded body straight into that library. An attacker on
the LAN (maintenance mode), a Web administrator, or anyone controlling or impersonating the provisioning service can therefore
flash a self-built kernel/rootfs: in emulation the firmware's unmodified updater accepted an attacker-built rootfs and wrote all
image entries into the target A/B partitions, and the attacker-built firmware booted as uid 0.

## Vulnerability Details

**Image format** (all multi-byte fields big-endian): `0x00` 16-byte magic `+<_>)<(>*<&>^<%>`, `0x3c` product id `3941`, `0x40` `BINN`,
`0x60` TypeHdr `{magic=0x7d9f8001, type=0, crc32}`, `0x6c` BinHdr = 11 × `{crc32, size, id}` (terminator `{0xffffffff, 0, 11}`), build
date at `+0x84`, header CRC32 at `+0x104`; payload from `0x174`: id 1 kernel uImage, id 3 rootfs, id 5 `customer`, id 6 `nvrservice`
(`/config`), each SquashFS-xz. `crc32_noinv(x) = zlib.crc32(x) ^ 0xFFFFFFFF`; the two header CRCs are taken over the
dword-byte-swapped headers left by `ota_ntoh_TypeHdr` / `ota_ntoh_BinHdr`. There is no signature, MAC or key anywhere.

**Integrity gate — `lib/libota.so` (sha256 `c0c54813…`, Thumb-2; offsets are ELF offsets).** Its import table holds only libc
I/O, string, `ioctl`, `vfork`/`execve` — no cryptographic symbol; the only "verify" strings are CRC re-checks of flash control
blocks. `ota_isValidTypeHdr` (`0x4ccc`) compares the magic and one CRC32; `ota_CrcTypeHdr` (`0x64cc`) and `ota_CrcBinHdr`
(`0x64ec`) are plain `ota_crc32_noinv(0xFFFFFFFF, …, 8 | 0x104)` calls.

![image](image/1.png)

`ota_ProgramBin` (`0x5828`) gates the BinHdr with `ota_CrcBinHdr == hdr[0x104]`, resolves each entry's partition through
libota's default `OtaRegister` map (id 1 `kernel`, 3 `rootfs`, 5 `customer`, 6 `nvrservice`; the number of the inactive bank is
appended, e.g. `rootfs1`) and calls `ota_ProgramImage` (`0x4dfd`), which runs `flash_eraseall -q /dev/mtdN` through `oSystem`
(`0x526c`) and `pwrite`s the chunks to `/dev/mtdN` (`0x55f2`). The per-entry payload CRC32 is compared only afterwards
(`0x5b9c`–`0x5bd0`, "… CRC 0x%x write failed, should be 0x%x") — the attacker's bytes are already in the standby bank.

![image](image/2.png)

**Entry points.**
1. *Maintenance CGI, unauthenticated.* `/customer/demo.sh:124-138` sets `postdetect=1` after a boot-time key event
   (`getFirstEvent`, codes 108/103/105/106/2) and runs `httpd -h /webroot -p 8080` as root; no `httpd.conf` exists in any of
   the three filesystems. `webroot/cgi-bin/ota-upgrade-cgi` (sha256 `d38d71d0…`) then checks only: 16-byte magic
   (`0x10d98`), product id — skipped when the image says `1001`/`1002` (`0x10dd4`–`0x10dea`) —, `memcmp("BINN", 4)` (`0x11bac`)
   and the material-version nibbles of `/etc/material.conf` (`0x11820`, a hardware downgrade guard, not a software version
   check); it then calls `ota_isValidTypeHdr` (`0x11bfe`), `ota_flash_partition_get_table` (`0x11c10`), `ota_ProgramBin`
   (`0x11c60`), `ota_switchSides` (`0x11c94`) and `oSystem("reboot")` (`0x11cbe`). No password, session or cookie is read.
2. *Web UI / TR-069 / FDPS (I10V, `customer/bin/I10V`).* The application imports `ota_file_upgrade_from_fp` (which runs the
   same five steps: `ota_isValidTypeHdr` → partition table → `ota_ProgramBin` → `ota_switchSides` → `ota_setUpgraded`) and
   contains the upgrade page variables (`SoftwareUpgrade_R`, `upgradeFile`), the TR-069 methods `dmcMethodUpgradeFile` /
   `dmcMethodUpgradeComplete` and the FDPS `otaRequest` / `otaFdpsStart` strings (default `FDPS Server : https://fdps.fanvil.com`).
   An HTTPS download protects the transport only — the image itself is never authenticated.

![image](image/3.png)

## Proof of Concept
Scripts and recorded output are in `poc/` (`poc/README.md`); everything was run on the analysis host against the unpacked
firmware, no device was contacted.
1. Unpack with `unsquashfs -offset 2296860|9976860|17423388` into `fs2296860/` (`/`), `fs9976860/` (`/customer`), `fs17423388/` (`/config`).
2. `bash poc/mk_poc_rootfs.sh .` — the vendor rootfs plus **one line** at the top of `/etc/init.d/rcS`:
   `echo "B16-15 POC: attacker-built firmware running, uid=$(id -u)" > /dev/console`, rebuilt with the vendor's SquashFS options
   (7,680,000 bytes, the same size as the vendor entry).
3. `python3 -I poc/craft.py make <vendor.z> img rootfs_poc.sqfs` — writes `t1_vendor.z`, `t2_tampered_stale_crc.z` (attacker
   rootfs, CRC32 fields left as shipped) and `t3_tampered_restamped.z` (CRC32 fields recomputed; sha256
   `6c2d1963608fa497c2fcb92dd7a2a4a77d3b241d564704c1f4c504a0ba644c16`). `restamp(vendor) == vendor` byte-for-byte.
4. Upload, as the upgrade page does — `multipart/form-data`, field `filename`, no credentials:
   `POST http://<device>:8080/cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit` (device in maintenance mode), or
   the Web UI "Upgrade Software" page on port 80.

## Emulation Verification
**Level 2 — the firmware's complete update entry point under qemu-arm (user mode, ARMv7 hard-float, vendor uClibc).**
`poc/ota_full.c` is a hosted harness that opens the image, seeks to the TypeHdr and calls the unmodified
`ota_file_upgrade_from_fp()`. Because QEMU has no SigmaStar NAND, a lab stand-in replaces the hardware: regular files bound
onto `/dev/mtdN` with `bwrap`, a synthetic U-Boot environment on `/dev/mtd8` (partition table taken from libota's default map),
and three shim functions (`ioctl` MEMGETINFO, `oSystem` erase command, `pwrite` = logged, then performed). No CRC or parsing
code is reimplemented.

```sh
sh poc/build_ota_full.sh fs2296860 ota_full
bash poc/run_l2_full.sh fs2296860 ota_full img . <out> t1_vendor t2_tampered_stale_crc t3_tampered_restamped
#  bwrap --bind / / --dev /dev --bind $FAKE/mtd* /dev/mtd* -- qemu-arm -L fs2296860 ota_full img/<image>.z
sh poc/run_l2.sh fs2296860 ota_check img <out>        # freestanding harness: the libota CRC32 functions only
```
Observed (`poc/evidence/l2_full_chain/transcript_full.txt`, `l2_qemu_user/transcript.txt`):
- `t1_vendor.z`: `active side 0`; `flash_eraseall -q /dev/mtd13…16`; 315 `pwrite` calls; afterwards all four image entries are
  found byte-for-byte in `kernel1`, `rootfs1`, `customer1`, `nvrservice1`.
- `t2_tampered_stale_crc.z`: kernel1 and **rootfs1 are written**, only then `Software Upgrade Failed. rootfs CRC 0x27c45f8d
  write failed, should be 0xa78c9baa...` → "ota program bin error" (2 of 4 entries in flash).
- `t3_tampered_restamped.z`: behaves exactly like the vendor image — header CRC32 `0x2927941d` and payload CRC32 `0x27c45f8d`
  accepted, all four entries including the attacker's rootfs (sha256 `8d8a1f27…`) written to the inactive bank.
- The final `ota_switchSides()` step fails on the stand-in (`Cannot write control block...`: no A/B control block was
  initialised), so `ota_file_upgrade_from_fp()` returns -1 after the programming for all three images.

![image](image/4_emulation.png)

**Level 1 — full-system QEMU (`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512`, Debian `vmlinuz-6.1.0-50-armmp`,
the three vendor filesystems as an initramfs, vendor `/sbin/init`, loopback-only `hostfwd`).**
```sh
bash poc/emu/stage.sh . ~/datasets/kernels/arm_virt maintenance      # initramfs; demo.sh key event simulated
python3 poc/emu/vm_poc.py --cpio guest.cpio.gz --kernel vmlinuz-6.1.0-50-armmp --img img --out <evidence>/l1_fullsystem --guest-cmd
```
Observed (`poc/evidence/l1_driver_stdout.txt`, `l1_fullsystem/`): 12 s after boot the guest answers
`GET /cgi-bin/webconfig?page=upgrade` with HTTP 200 and the upgrade form; `postdetect=1`, `httpd -h /webroot -p 8080` runs as
root (PID 180), there is no `/dev/mtd*`. `POST /cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit` **without any
credential**: 4 KB of random data → `basePacketHeaderCheck the file magic error!`; `t1`, `t2` and `t3` (20,450,332 bytes, ~8 s
each) → body `get_partition_table: parse env error` / `cant get partition tables`, console `OTA started (upgrade_and_reboot)
from 192.168.1.2 (null)` and `Software Upgrade Failed - cannot read partition table...` — i.e. the forged image passes every CGI
check and reaches libota, which stops only because the VM has no flash. A second VM booted from the attacker-built rootfs prints
`B16-15 POC: attacker-built firmware running, uid=0` on the serial console.

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| No signature check in libota.so | forged image passes all checks once its CRC32 fields match; rejected with the shipped ones |
| Payload CRC32 compared after the write | t2: tampered rootfs already in `rootfs1` when the CRC error is raised |
| CGI needs no authentication | uploads processed with no Cookie/Authorization; `OTA started … from 192.168.1.2` |
| Banked target partitions | names resolved to `kernel1`, `rootfs1`, `customer1`, `nvrservice1` (`active side 0`) |

Not exercised: the A/B control-block switch and reboot activation on real NAND, the Web UI / TR-069 / FDPS paths of I10V (the
application crashes in QEMU without the SoC drivers), default Web credentials, bootloader checks, the maintenance-mode window.

## Impact
An attacker-built image becomes the device's running firmware: persistent code execution as root on a door-phone controller —
control of the door relay, camera and microphone, SIP credentials and network credentials stored on the device, and a foothold
in the building's network. Because the data CRC is checked only after programming, even a corrupted image can leave the standby
bank unusable (bricking on a later bank switch), and nothing prevents flashing an old, vulnerable release.

## Suggested Remediation
1. Sign the firmware package (e.g. Ed25519/RSA-PSS over a manifest covering kernel and all filesystems) with an offline vendor
   key and verify it in `libota.so` against a public key stored outside the updatable area, before any `flash_eraseall`/`pwrite`.
2. Compute and compare every checksum over the staged image before writing to flash; keep the standby bank untouched on failure.
3. Require authentication for `/cgi-bin/ota-upgrade-cgi` and `webconfig` (or bind the maintenance httpd to a narrowly scoped,
   time-limited mode), and allow provisioning downloads only from authenticated servers.

## References
- Firmware URL: https://download.fanvil.com/Firmware/Release/i62/20261113/I62-fanvil-3941-full-V0.2.2-2.12.56-2524-D0.29.0-T2026-11-03-09.23.11.z
- Firmware ID: B16-15 (analysis report `analysis_batch_16/runs/B16-15/report.md`)
- Files: `lib/libota.so` `ota_isValidTypeHdr` 0x4ccc, `ota_ProgramImage` 0x4dfd, `ota_ProgramBin` 0x5828, `ota_file_upgrade_from_fp` 0x5c90;
  `webroot/cgi-bin/ota-upgrade-cgi` `basePacketHeaderCheck` 0x10d74, upgrade handler 0x11990; `/customer/demo.sh:124-138`.
- Evidence: `poc/evidence/` (static listings, CRC tables, qemu-arm and QEMU transcripts), `emulation_evidence/` (earlier boot record).

## Verification notes
Re-verified on 2026-12-29 against the firmware file (read-only, sha256 matches the queue entry). Confirmed from the original
analysis: the update entry points, `demo.sh:124-137`, `sigmastar_init.sh:11-21` (A/B `mtdblock14-17`), absent `/etc/httpd.conf`
and `/etc/groupId`, `MaterialVersion=\x01\x00\x00\x00`, the CGI call sites (0x11bac/0x11bfe/0x11c60/0x11c94) and strings
(0x12294/0x11d5c/0x11da0), the libota addresses (0x4ccc/0x4dfd/0x5828/0x5c90, `pwrite` 0x55f2), the absence of crypto imports and the
write-then-check order. Corrections: (1) the BinHdr CRC field at `+0x104` is **not** 0 — file offset 0x170 holds `c52e9515`,
the correct CRC32 of the byte-swapped header, and `ota_ProgramBin` enforces it (0x5892–0x58a2; `ota_CrcBinHdr` is at 0x64ec, not
0x5c14, and has no "skip" branch); the report read file offset 0x104, which lies in the header's zero padding. (2) The entries are
11 × 12-byte `{crc32, size, id}` records with numeric ids (terminator `{0xffffffff,0,11}`), not 32-byte TypeHdrs with partition
names; the names come from libota's `OtaRegister` map and get the target-bank number appended. (3) "Do not need to check this
Product ID" is printed when the image's product-id field is `1001`/`1002` (0x10dd4–0x10dea), not when `/etc/groupId` is missing
(with the file absent the helper returns 0, so an image id of 0 is accepted as a "group ID match"). (4) `libtr069Manager.so` and
`libvcore_fdmp.so` contain no upgrade/firmware strings; the TR-069/FDPS upgrade logic is in `I10V` itself. (5) The default Web
credentials assumed in the report were not verified for the i62, so the Web path is described as administrator-authenticated.

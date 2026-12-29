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
   `ota_CrcTypeHdr` is `ota_crc32_noinv(0xffffffff, hdr, 8)`.

![image](image/1.png)

2. `ota_nf_ProgramBin_to_ram` (0x2d00, static): `ota_CrcBinHdr(hdr) == hdr[+0x110]` ("APP file header bad crc"),
   then for every image `ota_crc32_noinv(0xffffffff, staged bytes) == slot.crc` ("ota id %d CRC 0x%x write
   failed"). CRC32 is enforced, but it is a public checksum: a modified package with recomputed fields is
   indistinguishable from a genuine one.

![image](image/2.png)

3. Per image `ota_nf_ProgramImage_to_ram` (0x2a88) writes the attacker's bytes to `/tmp/<partition>`, and
   `ota_burning_file_append` (0x274c) emits `mtd_debug erase/write /dev/mtd%d … /tmp/<partition>` plus
   `setctrl -s %d` into `/tmp/partition_burning.sh`; on success `/tmp/ota_download_success` is created and
   `ota_file_upgrade_from_fp` returns 0 ("Software Upgrade Successful. Please Reboot to Activate...").
4. The root loop started by init, `/usr/script/system_burning.sh`, waits for that marker and runs the generated
   script as root. Nothing is re-verified at this stage and no boot-loader check exists in the package.

![image](image/3.png)

**Gates outside libota (none cryptographic):** XGUI checks the file magic and the product id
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
3. Upload the forged package through the vendor form: `POST /upgrade.htm`, `multipart/form-data`, part `System`
   (done in the emulated device, see below). XGUI hands the file to `ota_file_upgrade_from_fp`; going by the
   vendor code the images are then staged, flashed by the root loop on its next iteration, and the phone reboots
   into the attacker's kernel and `/app`. This last step needs a real device (see Emulation Verification).

## Emulation Verification
Done on the analysis host with QEMU 10.2.1; all vendor binaries are unmodified. Commands and raw output:
`poc/README.md`, `poc/evidence/`.

**Level 2 - qemu-user, vendor `libota.so`** (`poc/run_l2.sh`: `qemu-arm -L <rootfs> ota_check t?.z`, each run
inside `bwrap --tmpfs /tmp`). The harness `poc/ota_check.c` contains no check of its own; the `[real]` lines are
the exported `ota_file_upgrade_from_fp(fp, NULL, fileLen)` called exactly as XGUI and the CGI call it.
- `t2` (modified, shipped CRC32): rejected by the vendor code - `Software Upgrade Failed - APP file header bad crc 0x1d6b5d01 0x4805f6ec`, return -1.
- `t3` (modified, CRC32 recomputed) and `t1` (genuine): **identical** vendor output. All CRC32 checks pass
  (`BinHdr 0x7542bfff`, LOGO `0x9757d022`, `/app` `0x0ceb6687` equal the forged values), the updater proceeds
  to the burning-command step and stops only at `partition info is error !` - the flash partition table that
  the VM does not have. The genuine package stops at the same line.
- Supplementary run (`ota_check_flash` = the same harness plus `poc/ota_flash_standin.c`, a stand-in for only the
  two NAND geometry queries `ota_flash_partition_size_get` / `ota_flash_partition_index_get`;
  `poc/evidence/l2_flash_standin_transcript.txt`): the vendor code now writes
  `mtd_debug erase /dev/mtd5 0x0 0x600000` and `mtd_debug write /dev/mtd5 0x0 0x510000 /tmp/kernel` into
  `/tmp/partition_burning.sh` for `t3` and `t1` alike and stops at the next flash item, the A/B control block
  (CTRL0/CTRL1); `t2` is rejected before a single byte is written.

![image](image/4_emulation.png)

**Level 1 - full-system QEMU** (`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M`, Debian
`vmlinuz-6.1.0-50-armmp`, vendor initramfs + `/customer` + `/app`, vendor `/sbin/init`; driver
`poc/emu/vm_poc.py`, staging `poc/emu/stage.sh`). XGUI (process `callManager`, `Server: Rapid Logic/1.1`)
answers on TCP 80 about 28 s after boot; `/usr/script/system_burning.sh` runs as root (PID 97).
- Default credentials confirmed: `admin` / `md5(admin:admin:<nonce>)` is accepted, `GET /upgrade.htm` returns the
  32,220-byte page containing `FORM_SOFTWARE`.
- `POST /upgrade.htm` with `t2`, `t3` and the genuine `t1`: XGUI logs `RCW_UPLD_ParseFileName … extension:[z]`,
  `file type=["System"]` and handled the upload requests (closing `t1` after header and returning `-1506 Invalid File!` on `t2`/`t3` before flash programming); `t2` and `t3` both get the -1506 page
  ("Invalid File! Please try again!"), the genuine package's response was cut after `HTTP/1.0 `. No staged files
  appear in `/tmp`, for the genuine package too: without NAND the device product id / partition table are
  unreadable.
- The vendor recovery CGI (`/webroot/cgi-bin/ota-upgrade-cgi`, run on the guest console with `poc/emu/cgi_run.sh`)
  prints `OTA started (upgrade) …` / `OTA Error: product id check failed` for `t2`, `t3` **and** the genuine `t1`.

![image](image/5_emulation.png)

| Claim (static) | Dynamic result |
|---|---|
| Only CRC32 guards the header and the images | Confirmed (L2): stale CRC32 rejected, attacker CRC32 accepted; t1 and t3 indistinguishable |
| Web login (`admin/admin`) and XGUI upload endpoint reachable | Partially confirmed (L1): login & upload form work; XGUI returned `-1506 Invalid File!` on test packages (`t2`/`t3`) without confirming L1 handoff to `libota.so` (`libota.so` gate itself confirmed in L2) |
| Flash, A/B switch, reboot | Not exercised: QEMU has no MTD/NAND, so even the genuine package stops at the partition table; with the geometry stand-in the `mtd_debug` commands are generated and the A/B control block is the next thing that needs NAND |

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

## Verification notes
- Re-verified against the real file (SHA-256 matches the queue entry): package layout and CRC coverage, all
  6 CRC32 fields, `libota.so` symbols (only CRC helpers), the Thumb listings of `ota_isValidTypeHdr` (0x2620),
  `ota_CrcTypeHdr`/`ota_CrcBinHdr` (0x3a70/0x3a8e), `ota_nf_ProgramBin_to_ram` (0x2d00), the XGUI (0x2547e2-0x2548d4)
  and CGI (0x11aae) call sites, `system_burning.sh` lines 11-30, and the shipped `admin` hash.
- Agreements with the original analysis report: verdict NO_VERIFY, CWE-494, function names/addresses, the
  CRC-only finding, the absence of crypto code, the flash loop, default `admin/admin`.
- Corrections / additions: (1) the BinHdr is 12 slots of 12 bytes with build date at +0x90 and CRC at +0x110
  (0x114 bytes total); the header CRC is computed after `ota_ntoh_BinHdr` byte-swaps the first 0x90 bytes; the
  TypeHdr CRC covers only magic and type. (2) The original report gives image offsets but not the slot
  sizes/ids (1, 5, 8, 11 with the sizes above); the two bitmaps it lists at 0x76ef78/0x76f4e4 lie inside the
  0xc88-byte LOGO slot at 0x76ed9c. (3) The chain sketch "XGUI httpd -> ota-upgrade-cgi" is imprecise: the
  normal-mode upload is handled inside XGUI, which imports `ota_file_upgrade_from_fp` itself; the CGI is the
  recovery-mode entry served from `/webroot`. Both call the same library function with `(FILE*, NULL, length)`
  and test only for -1. (4) `XGUI` passes `NULL` as the log stream, which is why libota prints nothing on the
  console during a web upload. (5) The package has a single packet (no `0x8ca09112` unifirmware part).
- Not verified: flashing on real hardware; whether a secondary check exists in the vendor boot loader (it is not
  part of this package); the TR-069 download path; the meaning of the 16 bytes at 0x10 (not an MD5 of the
  package or of any header range tested).

## References
- Firmware URL: https://downloads.openvox.cn/pub/firmwares/IP%20Phone/C220/C220-unified-release-a001-a001-2.12.23.5.1-kavlT2025-11-26-11.08.37.z
- Firmware ID: B16-18
- Files: `/lib/libota.so`, `/app/bin/XGUI` (import at Thumb 0x25485c), `/webroot/cgi-bin/ota-upgrade-cgi`
  (import at 0x11ab0), `/usr/script/system_burning.sh`, `/customer/romfs/html_simp/upgrade.htm`, `logon.htm`

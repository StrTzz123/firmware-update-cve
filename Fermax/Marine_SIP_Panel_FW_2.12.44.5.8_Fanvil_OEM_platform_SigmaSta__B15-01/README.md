# Fermax Marine SIP Panel 3919 — Unauthenticated recovery-mode upgrade CGI accepts attacker-built firmware (integrity check is CRC32 only) → persistent root code execution

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); related: CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (no credentials, but the unauthenticated path needs the panel to sit in recovery/first-boot mode; the same result through the normal-mode web upgrade with low-privileged web credentials is 8.8 `AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`) |
| Affected firmware | `FermaxSIPPanel2124458.zip` → `Fermax_SIP_Panel-3919-full-V0.2.2-2.12.44.5.8-1861-D0.29.0-T2024-01-22-10.22.09.z` (firmware 2.12.44.5.8; Fanvil OEM platform, SigmaStar SSD20x, ARMv7 hard-float, uClibc) |
| SHA-256 | ZIP `726fa913f89a089f4fc62b804fa9d5cb7fa169bd5150db637580e8002156c348` (17,706,406 bytes); inner `.z` image `85a77416b990f9aa2dddc448442c939c390380e8e6157c7a93ec2b5e105cc92d` (17,107,152 bytes) |
| Vendor | Fermax (Fanvil OEM: image tag `_PHON01IMAG3919`, FDPS host `fdps.fanvil.com` in `/lib/libvcore_ota.so`) |
| Firmware ID | B15-01 |
| Report date | 2026-12-29 (CST) |

## CVE Submission Summary
Fermax Marine SIP Panel 3919 firmware 2.12.44.5.8 accepts firmware images authenticated only by CRC32 checksums stored inside the image itself, with no cryptographic signature verification anywhere in the update chain. The recovery-mode maintenance web server exposes an unauthenticated upgrade CGI that writes a CRC-valid attacker image to flash and reboots into it, yielding persistent root code execution.
- **Affected Product & Firmware:** Fermax Marine SIP Panel 3919, firmware 2.12.44.5.8 (Fanvil OEM, SigmaStar SSD20x, ARMv7).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); related CWE-306 (Missing Authentication for Critical Function).
- **Vulnerable Component / Function:** `/cgi-bin/ota-upgrade-cgi` and `/lib/libota.so` (`ota_isValidTypeHdr`, `ota_ProgramBin`, `ota_crc32_noinv`).
- **Attack Vector & Preconditions:** Unauthenticated HTTP POST on TCP 8080 to a network-reachable panel in recovery/first-boot mode (CVSS 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Confirmed Impact:** Emulation confirmed unauthenticated CGI processing and acceptance of a CRC-recomputed tampered image by the vendor `libota.so` routines, enabling persistent root execution and A/B flash activation.

## Summary
Firmware 2.12.44.5.8 of the Fermax Marine SIP Panel (model 3919) never verifies a signature on firmware images: every
update path funnels into `/lib/libota.so`, whose only integrity checks are fixed magic strings and plain CRC-32 values
that are stored inside the image itself. One entry point, `/cgi-bin/ota-upgrade-cgi` served by BusyBox `httpd` on TCP
8080 while the panel is in recovery/first-boot mode, performs **no authentication at all**. An attacker with IP
reachability to a panel in that mode can POST a self-built image (kernel plus all three filesystems) whose CRC32
fields he recomputed; the panel writes it to the inactive flash bank, flips the A/B control block and reboots into
attacker code as root. Dynamic verification reproduced unauthenticated upgrade CGI processing and confirmed that the
firmware's own `libota.so` routines accept a modified image once its CRC32 fields are recomputed.

## Vulnerability Details
**1. An unauthenticated maintenance web server.** `/customer/demo.sh` asks `/sbin/getFirstEvent` for a key event at
boot. For event codes 108/103/105/106/2 it sets `postdetect=1` and, instead of the main application `I10V`, starts
`httpd -h /webroot -p 8080` (BusyBox 1.30.1, `/usr/sbin/httpd -> ../../bin/busybox`). There is no `httpd.conf` and no
`.htpasswd` in any of the three filesystems, so nothing protects `/webroot`. `/webroot/html/upgrade.html:130` posts
the image file to `/cgi-bin/ota-upgrade-cgi?page=upgrade&action=submit` (line 98 changes `page` to
`upgrade_and_reboot` when the default-checked "Reboot after successful upgrade" box, line 145, is ticked).

![image](image/1.png)

**2. The upgrade CGI checks nothing but the image.** `main` of `/webroot/cgi-bin/ota-upgrade-cgi` reads exactly four
CGI variables — `CONTENT_LENGTH`, `REQUEST_METHOD`, `QUERY_STRING`, `REMOTE_ADDR` (0x10f62–0x10f92, the only `getenv`
calls in the binary). The binary contains no password, cookie, session or `Authorization` handling. Its upgrade
handler (0x11828) streams the multipart body: `fread(0x40)` → `basePacketHeaderCheck` (16-byte magic) →
`fread(0x20)` → `memcmp("BINN")` → material-version gate (0x116f8, compares version nibbles *from the uploaded
header* with `/etc/material.conf`) → `ota_isValidTypeHdr` (0x11a96) → `ota_flash_partition_get_table` (0x11aa8) →
`ota_ProgramBin` (0x11af8) → `ota_switchSides` (0x11b2c) → `system("reboot")` (0x11b56).

![image](image/2.png)

**3. `libota.so` validates CRC32, nothing else.** `ota_isValidTypeHdr` (0x4300) requires magic `0x7d9f8001`, type 0 and
`ota_CrcTypeHdr(hdr) == hdr->crc`; `ota_ProgramBin` (0x4d9c) requires `ota_CrcBinHdr(hdr) == hdr[0x104]`, then
streams each payload entry to `/dev/mtdN` with `pwrite` while summing `ota_crc32_noinv`, and compares that sum with the
first CRC word of BinHdr entry *i* (`BinHdr + 12*i`, at 0x50f6–0x50fa) only *after* the bytes are written (0x50e6–0x50fa;
mismatch logs `Software Upgrade Failed. %s CRC 0x%x write failed, should be 0x%x`). Header CRCs are computed over the
host-order (byte-swapped) headers after `ota_ntoh_TypeHdr` / `ota_ntoh_BinHdr` (the 11 × 3 BinHdr words plus the word at
`+0x104`), and header failures log `Invalid OTA file header` or `APP file header bad crc 0x%x`. `ota_crc32_noinv`
(0x5880) is the standard reflected CRC-32 (init `0xFFFFFFFF`, no final XOR). No RSA/ECDSA/HMAC code, key or certificate is
linked or imported by the CGI, `libota.so`, `/sbin/post`, `libvcore_ota.so` or `libvcore_firmwareCheck.so` (the CGI and
`/sbin/post` depend only on `libota.so` + `libc.so.0`, the other three only on `libc.so.0`; none imports a crypto symbol,
and `libvcore_ota.so` carries only `"Firmware Digest"` / `"FDPS digest"` strings with no digest verification code linked),
so a CRC mismatch is the only thing an attacker has to avoid — and CRC32 carries no secret.

![image](image/3.png)

Image format recovered from the vendor image and confirmed by running the vendor routines on it (`poc/craft.py`):

| Offset | Size | Content | Integrity control |
|---|---|---|---|
| 0x000 | 16 | magic `+<_>)<(>*<&>^<%>` | `memcmp` in the CGI |
| 0x010 | 0x40 | packet header (`winline`, `_PHON01IMAG3919`, version `01 05 08`) | CGI product / material-version gate (attacker-controlled bytes) |
| 0x040 | 0x20 | `BINN` header | `memcmp("BINN")` |
| 0x060 | 0x0c | TypeHdr `{magic 0x7d9f8001, type 0, crc32}` | CRC32 over the first 8 bytes (after byte-swap) |
| 0x06c | 0x108 | BinHdr: 11 × `{crc32, size, id}` (big-endian), build date, header CRC at +0x104 | CRC32 over the first 0x104 bytes (after byte-swap) |
| 0x174 | 0x22675c | entry 0 (id 1): uImage kernel (LZMA) | entry CRC32, compared after `pwrite` |
| 0x2268d0 | 0x6ea000 | entry 1 (id 3): rootfs SquashFS (init, BusyBox, `/webroot`, `/lib/libota.so`) | same |
| 0x9108d0 | 0x454000 | entry 2 (id 5): `/customer` SquashFS (`demo.sh`, `I10V`) | same |
| 0xd648d0 | 0x2ec000 | entry 3 (id 6): `/config` SquashFS | same |

**Attacker model / preconditions.** The unauthenticated path requires the target to run in recovery/first-boot mode,
i.e. `getFirstEvent` reported one of the key codes at power-on; in that mode the maintenance server listens on
`0.0.0.0:8080` and the main application is not running. No credential, user interaction or race is needed. The same
CRC-only flash chain (`ota_file_upgrade_from_fp`) is also reached from the normal-mode web UI of `I10V` (HTTP Basic
realm "VoIP Phone", needs web credentials), from USB (`/sbin/post`), from the auto-upgrade server and cloud FDPS
channels (plain HTTP, `http://fdps.fanvil.com`) and from a TR-069 `Download` RPC — these additional entry points were
identified through strings and imports.

## Proof of Concept
`poc/craft.py` changes 28 bytes of the vendor image (build-date string in the BinHdr and the SquashFS `mkfs_time`
field of the rootfs) and writes two files: `t3_tampered_stale_crc.z` (CRC32 fields untouched) and
`t4_tampered_restamped.z` (CRC32 fields recomputed; `restamp()` reproduces the vendor image byte-for-byte when run on
the original). `craft.py info` shows every stored CRC32 equal to the value computed over the bytes.

```sh
python3 poc/craft.py make Fermax_SIP_Panel-3919-full-V0.2.2-2.12.44.5.8-1861-D0.29.0-T2024-01-22-10.22.09.z img/
# t3_tampered_stale_crc.z  sha256 c4735f0265d280ef00046ef7a781f9c3870f80573fb1d32d31396adabadcb0e1
# t4_tampered_restamped.z  sha256 692b54734a54b1bde7dc2cdeebd6b88b2861cd4bd8cd82fccb0554d5c4cd64b0
curl -F 'filename=@img/t4_tampered_restamped.z;type=application/octet-stream' \
     'http://<panel>:8080/cgi-bin/ota-upgrade-cgi?page=upgrade_and_reboot&action=submit'
```
The request above is the one sent to the emulated panel during verification (there with `page=upgrade`, so the VM is
not rebooted); no Cookie or `Authorization` header is sent. The same PoC images were then fed to the firmware's own
`libota.so` under qemu-arm (`poc/ota_check.c`).

## Impact
The image carries the kernel and all three filesystems, including `/etc/init.d/rcS` and `/customer/demo.sh`, and is
written to the inactive bank and activated by `ota_switchSides` + reboot. An attacker who can reach the recovery
server obtains persistent arbitrary code execution as root on the panel (intercom/SIP credentials, door/gate relay
control `OUT1`/`OUT2`, network access), and can brick devices with a CRC-correct but broken image. On an on-path
position against the HTTP auto-upgrade/FDPS channels or with web credentials, the same result follows from the missing
signature check alone.

## Suggested Remediation
1. Sign every image (all header and payload bytes) with a vendor key (e.g. Ed25519 or ECDSA P-256) and verify the
   signature in `libota.so` before the first `pwrite`, and again in the bootloader before booting, against a public key
   stored in read-only/OTP storage; reject unsigned images on every entry point (web, USB, auto-upgrade, FDPS, TR-069).
2. Authenticate `/cgi-bin/ota-upgrade-cgi` and the whole maintenance UI on :8080 (per-device secret bound to first-boot
   provisioning, or restrict recovery upgrades to the USB path requiring physical presence).
3. Serve cloud/auto-upgrade over TLS with certificate validation and record an anti-rollback counter in the A/B
   control block.

## Emulation Verification
**Full-system emulation (confirmed: unauthenticated processing).** QEMU 10.2.1,
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512` with Debian `vmlinuz-6.1.0-50-armmp` and an initramfs
assembled from the three vendor filesystems at their firmware mount points (`/`, `/customer`, `/config`), booting the
vendor `/sbin/init`. The start-up scripts were adapted to mount the vendor filesystems and write `postdetect=1` to
simulate the held boot key. The vendor `httpd` listened on `0.0.0.0:8080` (PID 116) and the host reached it through
`hostfwd=tcp:127.0.0.1:56149-192.168.1.179:8080` (`poc/emu/vm_poc.py`, plan in `poc/emu/plan.json`):

![image](image/4_emulation.png)

Without any credential, `GET /cgi-bin/webconfig?page=upgrade` returned the 5563-byte upgrade page (HTTP 200), and every
POST reached the upgrade handler: the CGI logged `OTA started (upgrade) from 192.168.1.2`. Random bytes were rejected
by the magic check (`basePacketHeaderCheck the file magic error!`). The vendor image and both attacker-modified images
passed the magic, `BINN`, version and TypeHdr gates and reached the flash partition-table lookup
(`Software Upgrade Failed - cannot read partition table...`). Additional boot records in `emulation_evidence/`
(`ReachOK`) confirm maintenance boot with `httpd` on port 8080 answering six unauthenticated GETs with HTTP 200, and
normal boot showing the `I10V` login page on port 80.

**User-mode emulation (confirmed: CRC32 is the only gate).** A freestanding ARM harness (`poc/ota_check.c`,
built by `poc/build_ota_check.sh`) is linked against the firmware's unmodified `/lib/libota.so`
(sha256 `b5dccd42…c66f`) and calls `ota_ntoh_TypeHdr`, `ota_CrcTypeHdr`, `ota_ntoh_BinHdr`, `ota_CrcBinHdr` and
`ota_crc32_noinv` with the same comparisons as `ota_isValidTypeHdr` / `ota_ProgramBin`
(`qemu-arm -L <rootfs> ota_check <image>`; transcript in `poc/evidence/l2_qemu_user/transcript.txt`):

![image](image/5_emulation.png)

| Verified behavior | Observed result |
|---|---|
| CGI on :8080 needs no authentication | HTTP 200 and handler output for requests without credentials (full system) |
| Only magic strings and the header-supplied version gate stand before `ota_isValidTypeHdr` | Vendor and modified images reach the partition-table step; random bytes fail the magic check |
| Header integrity = CRC32 | `ota_CrcBinHdr` rejects the modified image with the shipped CRC (`0x641faaf0` ≠ `0x8af91004`) and accepts it once the CRC32 is recomputed (`0x165ed647`) |
| Payload integrity = CRC32 | `ota_crc32_noinv` over the modified rootfs entry equals the recomputed field (`0x560ac765`); the vendor code returns "passes every integrity check" for the modified image |

## References
- Firmware URL: https://fermax.com/.doc-download?type=software&slug=firmware-marine-sip-panel-2-12-44-5-8&lang=null&index=5
- Firmware ID: B15-01
- Evidence: `poc/` (scripts), `poc/evidence/l1_fullsystem_run1/` (QEMU argv, curl argv, HTTP responses, serial console),
  `poc/evidence/l2_qemu_user/` (qemu-arm transcript), `emulation_evidence/` (boot record)

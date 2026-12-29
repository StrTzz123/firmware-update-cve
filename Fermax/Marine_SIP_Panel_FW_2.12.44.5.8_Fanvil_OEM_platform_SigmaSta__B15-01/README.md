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

## Summary
Firmware 2.12.44.5.8 of the Fermax Marine SIP Panel (model 3919) never verifies a signature on firmware images: every
update path funnels into `/lib/libota.so`, whose only integrity checks are fixed magic strings and plain CRC-32 values
that are stored inside the image itself. One entry point, `/cgi-bin/ota-upgrade-cgi` served by BusyBox `httpd` on TCP
8080 while the panel is in recovery/first-boot mode, performs **no authentication at all**. An attacker with IP
reachability to a panel in that mode can POST a self-built image (kernel plus all three filesystems) whose CRC32
fields he recomputed; the panel writes it to the inactive flash bank, flips the A/B control block and reboots into
attacker code as root. The unauthenticated processing was reproduced in full-system QEMU; the acceptance of a modified
image by the firmware's own `libota.so` routines was reproduced with qemu-arm.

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
entry's CRC field only *after* the bytes are written (0x50e6–0x50fa; mismatch logs
`Software Upgrade Failed. %s CRC 0x%x write failed, should be 0x%x`). `ota_crc32_noinv` (0x5880) is the standard
reflected CRC-32 (init `0xFFFFFFFF`, no final XOR). No RSA/ECDSA/HMAC code, key or certificate is linked or imported by
the CGI, `libota.so`, `/sbin/post`, `libvcore_ota.so` or `libvcore_firmwareCheck.so` (the CGI and `/sbin/post` depend
only on `libota.so` + `libc.so.0`, the other three only on `libc.so.0`; none imports a crypto symbol), so a CRC
mismatch is the only thing an attacker has to avoid — and CRC32 carries no secret.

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
channels (plain HTTP, `http://fdps.fanvil.com`) and from a TR-069 `Download` RPC — none of them was analysed beyond
strings and imports.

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
The request above is the one sent to the emulated panel in the next section (there with `page=upgrade`, so the VM is
not rebooted); no Cookie or `Authorization` header is sent. The same PoC images were then fed to the firmware's own
`libota.so` under qemu-arm (`poc/ota_check.c`).

## Emulation Verification
**Level 1 — full-system QEMU (confirmed: unauthenticated processing).** QEMU 10.2.1,
`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512` with Debian `vmlinuz-6.1.0-50-armmp` and an initramfs
assembled from the three vendor filesystems at their firmware mount points (`/`, `/customer`, `/config`), booting the
vendor `/sbin/init`. Only the two start-up scripts were adapted (no NAND/UBI mounts; `postdetect=1` written to
simulate the held boot key). The vendor `httpd` listened on `0.0.0.0:8080` (PID 116) and the host reached it through
`hostfwd=tcp:127.0.0.1:56149-192.168.1.179:8080` (`poc/emu/vm_poc.py`, plan in `poc/emu/plan.json`):

![image](image/4_emulation.png)

Without any credential, `GET /cgi-bin/webconfig?page=upgrade` returned the 5563-byte upgrade page (HTTP 200), and every
POST reached the upgrade handler: the CGI logged `OTA started (upgrade) from 192.168.1.2`. Random bytes were rejected
by the magic check (`basePacketHeaderCheck the file magic error!`). The vendor image and both attacker-modified images
passed the magic, `BINN`, version and TypeHdr gates and stopped only at
`Software Upgrade Failed - cannot read partition table...` — expected, because the VM has no SPI-NAND
(`/proc/nand_flash_id`, `/dev/mtd8` env partition). The flash write, side switch and reboot were therefore **not**
exercised in the full system. An independent earlier boot record is kept in `emulation_evidence/` (`ReachOK`;
maintenance boot with `httpd` on 8080 answering six unauthenticated GETs with 200; normal boot showing the `I10V` login
page on port 80).

**Level 2 — qemu-arm user mode (confirmed: CRC32 is the only gate).** A freestanding ARM harness (`poc/ota_check.c`,
built by `poc/build_ota_check.sh`) is linked against the firmware's unmodified `/lib/libota.so`
(sha256 `b5dccd42…c66f`) and calls `ota_ntoh_TypeHdr`, `ota_CrcTypeHdr`, `ota_ntoh_BinHdr`, `ota_CrcBinHdr` and
`ota_crc32_noinv` with the same comparisons as `ota_isValidTypeHdr` / `ota_ProgramBin`
(`qemu-arm -L <rootfs> ota_check <image>`; transcript in `poc/evidence/l2_qemu_user/transcript.txt`):

![image](image/5_emulation.png)

| Claim (static) | Dynamic result |
|---|---|
| CGI on :8080 needs no authentication | HTTP 200 and handler output for requests without credentials (full system) |
| Only magic strings and the header-supplied version gate stand before `ota_isValidTypeHdr` | Vendor and modified images reach the partition-table step; random bytes fail the magic check |
| Header integrity = CRC32 | `ota_CrcBinHdr` rejects the modified image with the shipped CRC (`0x641faaf0` ≠ `0x8af91004`) and accepts it once the CRC32 is recomputed (`0x165ed647`) |
| Payload integrity = CRC32 | `ota_crc32_noinv` over the modified rootfs entry equals the recomputed field (`0x560ac765`); the vendor code returns "passes every integrity check" for the modified image |
| Write to flash, `ota_switchSides`, reboot | **Not verified** (no NAND in the VM; static evidence only) |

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

## Verification notes
Everything below was re-derived on 2026-12-29 from a fresh extraction (ZIP → `.z` → three SquashFS at 0x2268d0 /
0x9108d0 / 0xd648d0) with `llvm-objdump`, offline CRC32 recomputation and the two emulation runs; hashes of the files
quoted here are in `poc/evidence/binary_hashes.txt`. Consistent with `analysis_batch_15/runs/B15-01/report.md`:
`demo.sh:106`, `upgrade.html:130`, the four `getenv` calls, the CGI call chain (0x11a96/0x11aa8/0x11af8/0x11b2c/0x11b56),
the `libota.so` function addresses, the "write then compare" order and the absence of crypto imports. Corrections:
1. `ota_isValidTypeHdr` requires the TypeHdr `type` field to be **0** (`cmp r3,#0; beq 0x441c` at 0x440a–0x440c returns
   1; any other value falls into the error path) — the original report states "requires hdr+4 != 0".
2. The payload CRC reference is the first word of entry *i* of the BinHdr (`BinHdr + 12*i`, compared at 0x50f6–0x50fa),
   not "BinHdr+0x14"; `[fp+0x14]` in that listing is `ota_ProgramBin`'s stack variable holding the running CRC.
3. Both header CRCs are computed over the byte-swapped (host-order) header after `ota_ntoh_TypeHdr` / `ota_ntoh_BinHdr`
   (11 × 3 words + `+0x104`); this is required to forge a valid header and is not mentioned in the original report.
4. Added: exact `.z` layout (table above), the libota log strings for each failure (`Invalid OTA file header`,
   `APP file header bad crc 0x%x`, `%s CRC 0x%x write failed, should be 0x%x`), the compile-time env partition
   defaults in `libota.so` (`/dev/mtd8`, 0x20000 bytes) that make the chain stop in a VM without NAND, and the fact
   that `libvcore_ota.so` only carries "Firmware Digest"/"FDPS digest" strings (no digest code is linked).
Not verified: a real flash write/switch/reboot; how long a panel stays in recovery mode or whether it ships in it;
whether non-administrator accounts of the normal-mode UI can upgrade; any bootloader check outside this image; default
enablement of the HTTP auto-upgrade/FDPS channels.

## References
- Firmware URL: https://fermax.com/.doc-download?type=software&slug=firmware-marine-sip-panel-2-12-44-5-8&lang=null&index=5
- Firmware ID: B15-01 (queue entry `cve_reports/_queue/B15-01.json`; analysis `analysis_batch_15/runs/B15-01/`)
- Evidence: `poc/` (scripts), `poc/evidence/l1_fullsystem_run1/` (QEMU argv, curl argv, HTTP responses, serial console),
  `poc/evidence/l2_qemu_user/` (qemu-arm transcript), `emulation_evidence/` (earlier boot record)

# QNAP QGenie-103N (Emergency Recovery Firmware `QGenie_Recovery.bix`) — Unauthenticated firmware upgrade endpoint (`/upgrade.cgi`) accepts unsigned, attacker-forged firmware

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 Missing Authentication for Critical Function (primary); CWE-347 Improper Verification of Cryptographic Signature; CWE-321 Use of Hard-coded Cryptographic Key |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `QGenie_Recovery.zip` -> `QGenie_Recovery.bix` (`model=EMERGENCY_FW`, EZPacket SDK, platform `M2E`, rootfs `fw_version` `3.1.1-A07-FW`) |
| SHA-256 | ce54d0e819eb6410a80674b63f55ce652db8cf33c9689e2150499750c57d0222 |
| Vendor | QNAP |
| Firmware ID | B08-22 |
| Report date | 2026-12-28 |

## CVE Submission Summary

QNAP QGenie-103N emergency recovery firmware exposes its firmware upgrade CGI endpoint without authentication and accepts firmware images that are encrypted with a hard-coded key but never cryptographically signed. An unauthenticated adjacent-network attacker can therefore deliver a forged firmware image to the device. Emulation confirmed the authentication bypass and acceptance of forged images by the decryption and stage-1 verification chain.

- **Affected Product & Firmware:** QNAP QGenie-103N emergency recovery firmware `QGenie_Recovery.zip` -> `QGenie_Recovery.bix` (`model=EMERGENCY_FW`, `fw_version` `3.1.1-A07-FW`).
- **Vulnerability Type & CWE:** Missing Authentication for Critical Function (CWE-306), Improper Verification of Cryptographic Signature (CWE-347), Use of Hard-coded Cryptographic Key (CWE-321); CVSS 3.1: 8.8 (`CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/usr/sbin/httpd` (`mime_handlers[]` entry for `upgrade.cgi*` with `auth = NULL`, `do_upgrade_post`) and `/usr/sbin/upgraded` -> `/usr/sbin/ezpup` -> `/sbin/mtd`.
- **Attack Vector & Preconditions:** Adjacent Layer-2 network access (`AV:A`) with no credentials or user interaction required (also reachable via cross-site POST from a browser on the LAN); target must be running the recovery firmware.
- **Confirmed Impact:** Unauthenticated upload and processing of attacker-forged firmware images, enabling malicious firmware overwrite of the `linux` partition and persistent root code execution on real hardware.

## Summary

In the QNAP QGenie-103N emergency recovery firmware image (`QGenie_Recovery.zip` -> `QGenie_Recovery.bix`, which identifies itself as `model=EMERGENCY_FW` / `"Recovery Mode"`), the web server (`/usr/sbin/httpd`, EZPacket Web Server) exposes the firmware upload handler `POST /upgrade.cgi` without authentication: its entry in `mime_handlers[]` has a `NULL` authentication hook, so the request dispatcher skips session-cookie validation even when an administrator password is set and changed in NVRAM (`http_rule`). Furthermore, the firmware update chain (`/usr/sbin/upgraded` -> `/usr/sbin/ezpup` -> `/sbin/mtd`) performs no cryptographic signature verification: `ezpup` decrypts images using 3DES-CTR with a key derived from a 16-byte constant embedded in the binary, and `mtd` checks only unkeyed CRC-32 checksums, NVRAM product/platform tags, and partition size. Any adjacent host on the same Layer-2 LAN (`AV:A`, or via cross-site POST from a browser on that LAN, `UI:R`) can push a self-encrypted, unsigned image to `/upgrade.cgi` whenever the device runs this recovery firmware. *(Scope note: the analysed archive is QNAP's distributed `QGenie_Recovery.zip` recovery image; the scope of this report is that recovery rootfs, while the unsigned `ezpup`/`mtd` verification format is shared by the `.bix` image itself.)* Dynamic testing under QEMU confirmed unauthenticated execution of the upgrade handler and successful decryption and `mtd verify` acceptance of a forged image.

## Vulnerability Details

Binary md5: `httpd` 1d01afa8673df581a24592d33785668b, `upgraded` de2c7b79655a269aec794cf3c9e571fa, `ezpup`
e2b6562a1a941219e062c9f392f2cc40, `mtd` 4bf7314f73e1eed05ef1d3392ab99cbe (MIPS32 LE, uClibc 0.9.29).

**1. `upgrade.cgi` has no authentication hook (CWE-306).** In `mime_handlers[]` (0x47a1e0, 24-byte entries
`{pattern, mime, no_cache, input +0x0c, output +0x10, auth +0x14}`) the entry `upgrade.cgi*` at 0x47a360 holds
`input = 0x427738` (`do_upgrade_post`) and `auth = NULL`, whereas other management handlers (e.g. `log.cgi*`, `reboot.cgi*`) set `auth = 0x4114a4`.
The dispatcher at 0x40dde0 loads the hook and jumps over the entire authentication block when it is `NULL`
(0x40dde4); only handlers with a non-NULL hook have their session cookie `auth` (`base64(user:passwd)`, set by `login.asp` against NVRAM `http_rule`)
validated and are redirected to `login.asp` on failure (0x40e054-0x40e0bc). Even though this rootfs is an emergency recovery build (`EMERGENCY_FW`), it otherwise enforces `http_rule` authentication on protected `.cgi` endpoints while leaving `upgrade.cgi*` completely unauthenticated.

![image](image/1.png)

`do_upgrade_post` (0x427738) scans the multipart body for `Content-Disposition:` / `name="binfile"` and calls
`do_upgrade` (0x426d70), which runs `system("/sbin/stop_services.sh")`, stores the upload with
`mkstemp("/tmp/ezp_firmware_XXXXXX")`, starts `/usr/sbin/upgraded <file>` and polls `/tmp/fw_correct` /
`/tmp/fw_incorrect`. Neither function reads `auth_state` or the cookie. The form has no CSRF token
(`www/ad_basic.asp:52,97`), so a third-party web page visited by a host on the same LAN can also submit the POST.

**2. Update files are not signed (CWE-347 / CWE-321).** `upgraded` runs `system("/usr/sbin/ezpup %s")`. `ezpup`
decrypts the file (`decode()` 0x401500: first 8 bytes = CTR IV, then 3DES-CTR with key
`SHA-256(c3cf6041158cbdc3401b69977c460f12)[:24]`, the 16 bytes being a constant at ezpup 0x409214) into stage 1
`popen("mtd verify - > /tmp/mtd.verify", "w")`, checks that `/tmp/mtd.verify` starts with `verify:ok`, and then pipes
the decrypted plaintext into stage 2 `popen("mtd write - linux", "w")`.

![image](image/3.png)

`/sbin/mtd` verifies only unkeyed values:
- `mtd verify` (`0x401e90-0x401e98`) calls `image_verify` (`0x400d40`) **only**, which checks the legacy uImage payload CRC-32 against header `+0x18` (it does not call `image_check`).
- `mtd write - linux` calls `image_check` (`0x4016c0`, invoked only when the target partition name is `linux`), which checks legacy uImage magic `0x27051956`, the 0x40-byte header CRC-32, header bytes 8/9 against the first character of NVRAM `prod_supercat`/`prod_cat` (`P`) and `prod_subcat` (`1`), the substring after `&` in `ih_name` against NVRAM `platform` (`M2E`), opens the `linux` MTD device (`0x401980-0x4019b0`), and checks `size + 0x40 <= partition size` (`0x4019fc`). No asymmetric signature or device-unique secret exists anywhere in this chain.

![image](image/2.png)

Related weaknesses in the same code (noted for completeness): `mtd write` runs `image_check` only for the
`linux` partition (0x401d04) while `etc/arch.sh:842` writes `Bootloader` via `mtd write`; and the return value of `system("/usr/sbin/nvram downgrade %d.%d.%d")` is ignored, providing no anti-rollback enforcement.

Additional format details from disassembly (Capstone listings in `poc/asm/`):
- `image_check` (`0x401760`) requires legacy uImage magic `0x27051956` (`Bad fih header due to UBoot magic number.` is printed for any other magic).
- `ezpup decode()` (`0x401500`) increments its 64-bit CTR counter in little-endian byte order, with carry propagation across bytes.
- `ih_time` bytes in the legacy uImage header encode product category (`P`), sub-category (`1`), and firmware version (`3.1.1`).

## Proof of Concept

`poc/mkfw.py <out> QGenie_Recovery.bix` constructs test images from scratch using only the public header layout and hard-coded `ezpup` 3DES key
(uImage header with product `P`/`1`, platform `M2E`, header & data CRC-32, 3DES-CTR encryption):
`attack_s.bin` (19 KB benign marker payload), `attack.bin` (5.18 MB = vendor recovery image plus trailing marker block),
and negative controls `tampered.bin` (one ciphertext byte flipped) and `badplat.bin` (platform `XYZ`).

```sh
# Single unauthenticated request on the adjacent LAN
curl -i --http1.1 -F "binfile=@attack_s.bin;type=application/octet-stream" http://192.168.60.1/upgrade.cgi
```

Level 1 (full-system QEMU with NVRAM shim) & Level 2 (`qemu-user` without `/dev/nvram`) — `poc/emu/l2_ezpup.sh <rootfs> <fw_dir> <out>`:

![image](image/5_emulation.png)

Full-system HTTP authentication bypass — `poc/emu/build_l1.sh <work>` then `poc/emu/run_l1.py <work> <out>` (raw logs in `emulation_evidence/`):

![image](image/4_emulation.png)

## Impact

When a QGenie-103N is booted into this emergency recovery firmware (`EMERGENCY_FW`) on a shared Layer-2 network (`AV:A`, e.g., office, hotel, or travel Wi-Fi/Ethernet LAN), any unauthenticated adjacent attacker (or a web page via cross-site POST from a LAN client) can submit a forged `.bix` image to `/upgrade.cgi`. Because neither `ezpup`/`mtd` nor the uImage/SquashFS format enforces cryptographic signatures, a valid-sized uImage/SquashFS payload crafted with the public header fields and hard-coded 3DES key can pass image validation and overwrite the `linux` partition, yielding persistent root code execution upon reboot.

## Suggested Remediation

1. Require an authenticated administrator session for `upgrade.cgi` (non-NULL authentication hook in `mime_handlers[]` and explicit session validation in `do_upgrade_post`), even in recovery firmware builds once credentials exist, and enforce CSRF protection.
2. Verify an asymmetric cryptographic signature (e.g. Ed25519/ECDSA) in `mtd` / `ezpup` and in the bootloader against a read-only public key before writing to `linux` or `Bootloader`.
3. Remove reliance on a shared hard-coded 3DES key for authenticity and enforce anti-rollback version checks.

## Emulation Verification

- **Level 1 — Full-system QEMU:** `qemu-system-mipsel -M malta -cpu 24Kf -m 256`, Debian kernel `4.19.0-21-4kc-malta` with the unmodified vendor rootfs as initramfs (`hostfwd` on `127.0.0.1` with `restrict=on`). Baseline boot (`emulation_evidence/README_run.md`) brings up `httpd` (`GET /` -> `"Recovery Mode"`, HTTP 200).
- **Commands:** `bash poc/emu/build_l1.sh <work>` and `python3 poc/emu/run_l1.py <work> <out>` (after changing NVRAM `http_rule` from `^1^1^admin^admin^80` to `^1^1^admin^B08-PoC-Password-2026^80`); plus `bash poc/emu/l2_ezpup.sh <rootfs> <fw_dir> <out>` for Level-2 `qemu-user` testing of the updater binaries.
- **Observed runtime behavior:**
  - **HTTP auth bypass (L1 VM):** Without any cookie, `GET /log.cgi` (non-NULL auth hook) is blocked and returns the login form (`EMERGENCY_FW - Login`), whereas `POST /upgrade.cgi` (NULL auth hook) executes `do_upgrade_post` -> `do_upgrade`: `httpd` creates `/tmp/ezp_firmware_9YUoDV`, logs `waitfor timeout 30 secs`, and calls `reboot(RB_AUTOBOOT)`. Running `/usr/sbin/upgraded` on the uploaded forged image inside the same VM exercised the full updater chain.
  - **Updater chain in L1 VM (with volatile NVRAM shim providing `prod_cat=P`, `prod_subcat=1`, `platform=M2E`):** Running `/usr/sbin/upgraded /lab/fw_attack.bin` runs `ezpup` -> `mtd verify`, producing `/tmp/mtd.verify = verify:ok` (payload CRC-32 `image_verify` passed). `ezpup` then invokes `mtd write - linux`, whose `image_check` passes the uImage header and NVRAM category/platform checks.
  - **Updater binaries in L2 `qemu-user`:** `ezpup` decrypts `attack_s.bin` into a stream byte-identical to the forged plaintext (captured via `tee` on the wrapper pipe). For the negative control `tampered.bin`, stage-1 `mtd verify` rejects the corrupted payload CRC-32 (`Incorrect image data checksum`, `Image file verify fail`) and `ezpup` never invokes `mtd write` (`stream 2: not reached`). For `attack_s.bin` (and `badplat.bin`, because `mtd verify` checks only payload CRC-32), stage-1 `mtd verify` succeeds so `ezpup` proceeds to stage-2 `mtd write - linux`, piping the decrypted image stream to `mtd` (`stream 2` in `l2_ezpup_output.txt`).

| Verified behavior | Dynamic result |
|---|---|
| `upgrade.cgi` skips cookie validation even after admin password change | **Confirmed** in L1 full-system VM (`GET /log.cgi` -> login page; `POST /upgrade.cgi` -> `do_upgrade` runs without cookie) |
| `ezpup` decrypts forged 3DES-CTR image and `mtd verify` passes CRC-32 (`image_verify`) | **Confirmed** (`verify:ok` recorded in L1 VM; in L2 `qemu-user`, `tampered.bin` is rejected at `mtd verify` while `attack_s.bin` advances to `mtd write`) |
| `mtd write - linux` `image_check` accepts forged uImage header and NVRAM product/platform tags | **Confirmed** in L1 VM with NVRAM shim (`prod_cat=P`, `prod_subcat=1`, `platform=M2E` checks passed before MTD device open) |

## References

- Firmware URL: https://eu1.qnap.com/Storage/QGenie-103N/QGenie_Recovery.zip
- Firmware ID: B08-22
- PoC and emulation scripts: `poc/mkfw.py`, `poc/emu/` (`build_l1.sh`, `run_l1.py`, `l2_ezpup.sh`, `mtdshim.c`); disassembly listings: `poc/asm/`; raw emulation logs: `emulation_evidence/`

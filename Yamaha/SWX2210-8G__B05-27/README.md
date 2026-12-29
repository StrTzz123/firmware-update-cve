# Yamaha SWX2210-8G — Firmware update has no signature check (XOR + keyless CRC32 + `QT08` magic only); a forged image is handed to the flash routine

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-494 (Download of Code Without Integrity Check), CWE-319 (Cleartext Transmission of Sensitive Information) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (on-path attacker against the default `http://` download; see Verification notes) |
| Affected firmware | swx2210-8g.bin — Rev.1.02.14 (header words 1/2/14/0), build `Feb  7 2025 14:45:31` (Nucleus PLUS RTOS, MIPS32 big-endian) |
| SHA-256 | a3807a9730bdc10383ac7f37ebaff5a044a3f9fff4d95cb2d27c26ecadc0f965 |
| Vendor | Yamaha |
| Firmware ID | B05-27 |
| Report date | 2026-12-29 |

## Summary

The Yamaha SWX2210-8G switch installs firmware without any authenticity check. Before a downloaded or
uploaded image is written to flash, the device only removes a fixed XOR obfuscation, compares a keyless
CRC32 with the last four bytes of the file, checks the magic `QT08` and compares revision numbers. No
signature, MAC or vendor key is involved, and the 512-byte XOR key is stored in the firmware (and is
readable in clear in every vendor file). Executing the vendor's own update functions under Unicorn with an
image rebuilt from scratch (patched payload, new gzip stream, revision bumped, CRC32 recomputed) shows it
accepted and passed to the flash routine. The built-in download URL is plain `http://`, so an attacker who
can intercept that download — or anyone who supplies a file to the TFTP or Web upload paths — can install
arbitrary code with full control of the switch.

## Vulnerability Details

Addresses are runtime VAs of `app.bin` (the inflated gzip member; `0x80000000 +` file offset); all were re-derived with `poc/`.

### 1. File layout (`poc/unpack.py`, Python standard library only)

| Offset (de-obfuscated container, 3,591,358 B, sha256 2b4f048b…eaa09) | Content |
|---|---|
| 0x000 | `QT08` header, 0x200 B: +0x0c four big-endian halfwords 1/2/14/0, +0x18 build stamp, +0x34 `YAMAHA`, +0x60 little-endian length 0x36ccba (= file size − 4) |
| 0x100 | start-up stub (0x70 B); 0x200–0x1fff is all zero |
| 0x2000–0x7a27 | second-stage loader: zlib `inflate 1.0.4`, messages `Org_Len=0x%x, Org_CRC=0x%x, Len=0x%x, CRC=0x%x` (length/CRC comparison of the inflated image; no signature-related strings) |
| 0x7a28 | gzip member (FNAME `SWX2210-8G.bin`) → `app.bin`, 10,277,880 B (sha256 7a2a87be…3bc9) |
| last 4 B | zlib CRC32 of bytes [0, len−4), little-endian: 0x3396c8c5 (recomputed, equal) |

The distributed file is this container XORed with a 512-byte keystream that restarts every 512 bytes.
Because container bytes 0x200–0x3ff are zero, the ciphertext at 0x200–0x3ff *is* the keystream:
`dec[i] = raw[i] ^ raw[0x200 + (i % 512)]`. The same 512 bytes are stored in the application image at
app.bin+0x9c9810 (VA 0x809c9810) and are what the device's `xor_decode()` uses:

![image](image/2.png)

### 2. The update check: de-obfuscate, CRC32, magic, revision numbers

`firmup_check()` at 0x80290540 is called by the CLI `firmware-update execute` handlers at 0x800f3624,
0x800f3a20 and 0x800f3bb4 and by the Web GUI code (0x80544230, 0x80544acc). It takes the downloaded file
from `[0x809e2c4c]`, de-obfuscates it in place, and runs the checks shown below — and nothing else:

![image](image/1.png)

1. `xor_decode(buf, len)` (0x8056c0b0) with the key table at 0x809c9810.
2. `crc32(buf, len-4)` (0x801012f4, table-driven, zlib-compatible) against the 4-byte trailer; on
   mismatch: `Check CRC fail` / `Invalid CRC`, state 3, buffer released, return 0.
3. `strcmp(buf, "QT08")` (0x80102218); on mismatch: `Invalid magic code`.
4. The four version halfwords (+0x0c/+0x0e/+0x10/+0x12) are formatted with `%02u`, converted with `atoi`
   and compared with the running image's header (copy at 0x80bf0c40): `Found the new revision firmware`
   (state 1), `Found the old revision firmware` or `Not Found the new revision firmware` / `This is the
   latest revision`. An older revision is refused with `Do not allow to revision-down` unless the byte at
   0x809e2c48 is set (stored by `firmup_start` 0x80292450 from a `firmware-update` setting of the command
   handler, apparently `firmware-update revision-down`). A separate "prohibited revision" rule
   (0x80290c28–0x80290cd4) applies only to images whose third version word is below 11.

No cryptographic primitive is executed on this path: the emulated vendor code only calls `xor_decode`,
`crc32`, `memcpy`, `strcmp`, `snprintf` and `atoi`. The image bundles OpenSSL 1.0.1u (`RSA_verify`,
`EVP_VerifyFinal`, `ecdsa` strings are present) for HTTPS and the Web certificate, but no update function
calls it, and no firmware-verification key or certificate is stored (no PEM key strings at all).

### 3. Write to flash, the plain-HTTP default URL and the other entry points (none signed)

After the administrator answers `Y`, the CLI handler calls `firmup_exec(1)` (0x80291124, also called by the
Web code at 0x80544ae4). It only tests the state word and hands the same buffer to the flash routine, then
resets the device; nothing is re-checked. The same `rom_write` routine (0x804d17a4) is called by the TFTP
handler (0x803f5b2c), the L2MS import (0x80303b48) and the Web handler (0x8054541c).

![image](image/3.png)

- **TFTP handler** (0x803f5600): `xor_decode` → `crc32` → trailer compare → `strcmp("QT08")` at 0x803f5768
  → "prohibited revision" rule → `rom_write` at 0x803f5b2c (`poc/evidence/disas_tftp_check.txt`).
- **L2MS firmware import** (0x80303400–0x80303b60; Yamaha's switch-cluster feature, a member switch
  receives a firmware file from the manager switch): `Received firmware from manager(%s)`,
  `Import Bulk File CRC check Pass!`, `xor_decode` (0x803037b8) → `crc32` (0x803037cc) → `strcmp("QT08")`
  (0x8030386c) → "prohibited revision" rule → `rom_write` (0x80303b48), `Restart for update firmware.`
- **Web upload** (0x80544e9c–0x80545140): CRC32 of the file *as received*; only if that fails,
  `xor_decode` and CRC32 again (so a non-obfuscated container is accepted as well); "prohibited revision"
  rule; then either header+0x64 equal to `SWX2210-8G` or the `QT08` magic; then the same
  `firmup_check` / `firmup_exec` (`poc/evidence/disas_web_check.txt`).

## Proof of Concept

1. De-obfuscate and split the vendor file: `python3 -I poc/unpack.py swx2210-8g.bin <work>` → `dec.bin`,
   `app.bin` (`poc/evidence/unpack.log`).
2. Build the forged file: `python3 -I poc/forge.py swx2210-8g.bin <work>/images` (`poc/evidence/forge.log`).
   The script replaces the copyright string at app.bin+0x61ebf2 by `TAMPERED-B05-27`, sets Rev.1.02.15.00
   and a new build stamp (39 bytes of the inflated image differ), compresses the image with stock zlib,
   keeps the vendor gzip header, re-stamps the container header, computes the CRC32 trailer and XORs
   everything with `raw[0x200:0x400]` → `forged.bin` (3,564,924 B, sha256 e75b114a…3c25) and
   `forged_stale_crc.bin` (same content, vendor CRC value kept, sha256 103db304…2654e).

3. Feed the file to the vendor update code (`poc/emu_firmup.py`, next section): the vendor's `crc32`
   returns the forger's value, the magic matches, the image is announced as `New Revision: Rev.1.02.15`,
   and after `Y` the tampered payload reaches the flash routine:

![image](image/4_emulation.png)

4. Network variant (not executed): while an administrator runs the firmware update, answer the switch's
   plain `GET http://www.rtpro.yamaha.co.jp/firmware/revision-up/swx2210-8g.bin` with `forged.bin`
   (on-path position or spoofed DNS), or hand the file to the TFTP or Web upload path.

## Emulation Verification

- **Level:** function-level emulation of the vendor application image with Unicorn 2.1.4 (MIPS32
  big-endian; the `user_mode` fallback of `tools/emu/EMULATION_GUIDE.md`). Full-system QEMU (Level 1) is
  not feasible: the firmware is a bare Nucleus PLUS image for a Realtek RTL8380 MIPS board (no rootfs, no
  ELF process, no QEMU machine model). The earlier harness attempt is recorded in `emulation_evidence/`:
  `emu_boot_probe.py` → `UnsupportedArch`; the raw file as initramfs of the Debian armmp kernel →
  `Initramfs unpacking failed: no cpio magic` / `Kernel panic` (bottom of the figure below).
- **Commands** (`poc/reproduce.sh`; about 5 s per case):
  `~/.conda/envs/iotverify/bin/python -I poc/emu_firmup.py <work>/unpack/app.bin <work>/unpack/dec.bin
  [--running 1,2,13,0] [--revdown 0|1] [--dlstate N] <image.bin>`. `app.bin` is mapped at 0x80000000, the
  file under test is placed in the download buffer `[0x809e2c4c]` exactly as received (still XORed), and
  the vendor `firmup_check()` and then `firmup_exec(1)` (the step after `Y`) execute unmodified. Only I/O
  and OS services are stubbed: console/syslog output, `free`, the flash routine (records its arguments and
  the SHA-256 of the buffer instead of writing) and the three reset calls.
- **Observed** (`poc/evidence/emu_*.log`):

| # | Input | Running rev. / settings | Vendor code behaviour | Result |
|---|---|---|---|---|
| 1 | vendor `swx2210-8g.bin` | 1.02.14 | CRC 0x3396c8c5 = trailer, `QT08`, `This is the latest revision` | not written |
| 2 | vendor file | 1.02.13 | `Found the new revision firmware` → `Y` → `rom_write(0, buf, 3591358)`; buffer sha256 = container hash 2b4f048b…, inflated image = 7a2a87be… | written (control: genuine image) |
| 3 | `forged.bin` | 1.02.14 | CRC 0xdba0ebc5 = forger's trailer, `QT08`, `New Revision: Rev.1.02.15` → `Y` → `rom_write(0, buf, 3564924)`; inflated image contains `TAMPERED-B05-27` | **written** |
| 4 | `forged_stale_crc.bin` | 1.02.14 | computed 0xdba0ebc5 ≠ trailer 0x3396c8c5 → `Check CRC fail` / `Invalid CRC` | not written |
| 5 | `forged_old.bin` (Rev.1.02.13) | revision-down = 0 | `Found the old revision firmware`, `Do not allow to revision-down` | not written |
| 6 | `forged_old.bin` | revision-down = 1 | `Update to this firmware? (Y/N)` → `Y` → `rom_write` | written |
| 7 | `forged_plain.bin` (no XOR layer) | 1.02.14 | `xor_decode` scrambles it → CRC mismatch → `Check CRC fail` | not written |
| 8 | `forged_stale_crc.bin` | download-state word = 1 | CRC step skipped (no `crc32` call), `QT08`, new revision → `Y` → `rom_write` | **written** |

![image](image/5_emulation.png)

Static and dynamic results agree: the only functions on the path are `xor_decode` ×1, `crc32` ×≤1,
`strcmp` ×5, `atoi` and `snprintf` per run; a recomputed CRC gets a rebuilt image through; the downgrade
gate is the `revision-down` byte; and with the download-state word at 1 the CRC step is skipped.
Not exercised: the HTTP/TFTP transfer and the Web handler itself, the real flash write and reboot
(stubbed), the remaining logic of the TFTP and L2MS paths, the boot loader, and which CLI invocation sets
the download-state word to 1 (the handler at 0x800f3410 passes 1 when its second argument is 1).

## Verification notes

Re-verified against the real file (read-only): SHA-256, the XOR keystream and its equality with
app.bin+0x9c9810, the container header, the CRC32 trailer (0x3396c8c5), the gzip member, and all addresses
and strings quoted above (`poc/evidence/static_checks.txt`, `disas_*.txt`). Differences from
`state/batch_05_reports/B05-27/report.md`:

1. The little-endian total length is at header +0x60 (0x36ccba = file size − 4); +0x50 holds 0x20.
2. The update logic is two functions: `firmup_check` 0x80290540–0x80291120 and `firmup_exec`
   0x80291124–0x80291308; the flash call is `rom_write(0, buf, len)` at 0x802911f4 (report: one function).
3. The report attributes the downgrade gate to the "prohibited revision" branch (0x80290c2c). They are two
   rules: the revision comparison is gated by the byte at 0x809e2c48 (confirmed by emulation), while the
   "prohibited revision" rule at 0x80290c28 only concerns images whose third version word is below 11.
4. Not in the report: the CRC comparison is skipped when the download-state word at 0x809e2c3c is non-zero
   (`bnez` at 0x802906f0; value 2 = aborted download). The Web upload path also accepts non-obfuscated
   containers, and a fourth check site exists in the L2MS firmware import (0x803037b8–0x80303b48).
5. Confirmed as stated: default URL literal at app.bin+0x63bfa4, referenced at 0x801011e0 (`strcmp` with
   the default), 0x805049e8 (written as default `firmware-update url` setting) and 0x80545dc8 (Web page);
   key table at 0x9c9810; identical CRC32 + magic checks at the CLI/HTTP, TFTP and Web sites.
6. CVSS assumptions: AC:H and UI:R because the attacker must sit in the download path and an administrator
   must run the update and answer `Y`. For the administrator-supplied-file variant (Web/TFTP),
   `AV:N/AC:L/PR:H/UI:R/S:U/C:H/I:H/A:H` = 6.8. No automatic or scheduled update was found in the image;
   the L2MS import was not assessed as an attack path. (The Codex record in `emulation_evidence/` stopped
   at the harness level; its blocker — no rootfs — is a property of this RTOS firmware.)

## Impact

An attacker on the update path gets persistent, privileged code execution on the switch: a backdoored
image is written to flash and run at the next boot with full control of the monolithic system. This
exposes all traffic crossing the switch and the credentials configured on it (RADIUS/TACACS+ keys,
management password) and turns the device into a foothold in the management network; through the L2MS
import, member switches of a cluster inherit whatever the "manager" sends. Since the revision gate is a
number the attacker chooses, and older revisions are accepted when `revision-down` is permitted,
vulnerable releases can also be reinstalled.

## Suggested Remediation

1. Sign the firmware container (e.g. RSA-3072 or ECDSA P-256 over a digest of the whole file) and verify
   the signature with a public key fused into the device before every write to flash — in the CLI/HTTP,
   TFTP, L2MS and Web paths — and again in the boot loader; reject unsigned images.
2. Drop the XOR obfuscation (it is not a security control) and download updates over HTTPS only, with
   certificate validation and a pinned CA, instead of the hard-coded `http://` URL.
3. Enforce revision monotonicity with a hardware-protected anti-rollback counter if downgrades must be
   supported, and make the CRC32 step unconditional.

## References

- Firmware URL: http://www.rtpro.yamaha.co.jp/RT/firmware/firmware.php?model=swx2210-8g&rev=0102&step=3&bin=swx2210-8g.bin
- Firmware ID: B05-27 (queue entry `cve_reports/_queue/B05-27.json`, verdict `NO_VERIFY`)
- Scripts and logs: `poc/` (`README.md`); full-system attempt record: `emulation_evidence/README_run.md`

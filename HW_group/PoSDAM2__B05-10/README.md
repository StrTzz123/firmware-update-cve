# HW group PoSDAM2 — Firmware update container (.hwg) uses only key-less XOR obfuscation with no container signature field (device-side updater unverified)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (see attacker model below) |
| Affected firmware | `posdam2_3-9-1-7215.hwg` (HW group PoSDAM2 / Poseidon2 family, version 3.9.1 build 7215) |
| SHA-256 | `cde2852e6513b7cdf39fdab65dc3795741241c8f4e2e36246098a3e98bd0406c` (1,033,594 bytes) |
| Vendor | HW group (HWg) |
| Firmware ID | B05-10 |
| Report date | 2026-12-29 |

## Summary
The firmware update package (`.hwg`) for the HW group PoSDAM2 is a partial flash image obfuscated solely with a
fixed, key-less XOR stream: `plain[i] = cipher[i] XOR ((0x52 + 7*i) mod 256)`. The container has no outer header,
trailer or manifest carrying a digital signature, and its 28 internal file-system block headers contain only
attribute and index bytes. However, the device-side HTTP upload handler, de-obfuscation routine and flash updater
reside in flash regions omitted (`0xFF`-filled) from this `.hwg` archive, so device-side acceptance of a modified
package could not be audited or tested on hardware (`status: partially_confirmed`). If the resident updater performs
no out-of-band or fixed-offset cryptographic check beyond de-obfuscation and structural parsing, an authenticated
operator (or an on-path attacker replacing an unverified download) could re-encode modified ColdFire code into a
structurally valid `.hwg` archive.

## Vulnerability Details

**1. The container has no cryptographic protection.** Every byte of `posdam2_3-9-1-7215.hwg` goes through the same
transform (verified in `poc/evidence.py`): HTML/XSL text, ColdFire machine code and even the erased-flash runs
(`0xFF`, 17.7 % of the image) all decode with `k[i] = (0x52 + 7*i) & 0xff`. There is no container header or
trailer: the first block header starts at offset 0 and the file ends with 9 bytes of `0x1A` padding right after the
last data block, so there is no field in which a signature could live.

![image](image/1.png)

**2. Decoded layout.** The plaintext is a ~1 MB flash image holding a simple file system: at least 28 blocks (one
at offset 0, 27 after `0xFF` gaps), each introduced by a 9-byte header `[attr u24][00][idx u16][flag]["D2 04"]`
(attributes and a file index only — no length, CRC or MAC). The blocks contain ColdFire V2 code (e.g. the flash/QSPI
driver at `dec.bin:0xE5BCB`, file idx 74), the web UI (HTML, XSL, CSS, JS, PNG, MIB) and string pools. Once decoded,
the firmware is plain machine code and plain text, e.g. the driver routines below.

![image](image/3.png)

**3. Update entry points (decoded-image offsets, `dec.bin`):**
- `0x06C34B` built-in page: `<form enctype="multipart/form-data" name="form1" method="post" action="upload">`
- `0x06BCC8` / `0x06BCCD` string pool: `".hwg"` and `"upload"`; `0x06BC98` `"multipart/form-data;"` (multipart parser)
- `0x0A3953` and `0x0E5108`: `Upgrade only in http mode` — the UI disables the upgrade button when HTTPS is on, so
  uploads to the device run over cleartext HTTP; `0x0644F2`: `<URLUploadFW> http://www.hw-group.com/download/fw/version/poseidon2.js`
  (a plain-HTTP version-check JavaScript URL embedded in the UI; how the operator fetches the `.hwg` binary itself is external to this string)
- `0x0B4A6B` `Successfully uploaded, wait a while until flashed and restarted` (page at `0x0B49EA`),
  `0x0B4ADF` `Error during upload. Invalid firmware file.` (page at `0x0B4AC2`), `0x0B4B22`
  `File System Corrupted - Please upload new firmware.`

![image](image/2.png)

**4. Scope and limitation of static verification.** Decoded block headers carry only `[attr u24][00][idx u16][flag]["D2 04"]`
with no per-block length, CRC or signature field, and the file ends immediately with 9 bytes of `0x1A` padding after
the last block (no outer signature trailer). Visible certificate strings (`Public key certificate file, ext. *.crt`)
belong to the web UI TLS certificate import, though low-level cryptographic constant offsets were not exhaustively
traced because **the HTTP upload handler (`POST upload`), the flash updater and the device-side de-obfuscation loop
are not included among the blocks shipped in this `.hwg`** (503 `jsr`/`jmp` targets fall into `0xFF` unshipped flash
regions). Consequently, while the `.hwg` container itself is demonstrably obfuscated only by a key-less XOR formula
with no signature envelope, whether the resident bootloader/updater on a physical device enforces any fixed-offset
checksum or rejects forged packages remains unverified and requires hardware testing.

## Proof of Concept
Scripts are in `poc/` (run from the report directory; standard library only, except that the Unicorn harness needs
`~/.conda/envs/iotverify/bin/python`; `posdam2_3-9-1-7215.hwg` below stands for the path of the downloaded file).
`hwg_tool.py` implements the vendor transform — the same function decodes and encodes.

```sh
python3 poc/hwg_tool.py decode posdam2_3-9-1-7215.hwg orig.dec.bin      # sha256 8609dac2...a629c963 = coherent flash image
python3 poc/evidence.py posdam2_3-9-1-7215.hwg                          # all offsets/tables quoted above
# patch two bytes of vendor code in the plaintext and re-encode with the public keystream:
python3 poc/hwg_tool.py forge posdam2_3-9-1-7215.hwg forged.hwg e617d ef     # dec.bin 0xE617D: f7 -> ef
python3 poc/hwg_tool.py forge forged.hwg forged2.hwg e613f 5a                # dec.bin 0xE613F: 10 -> 5a
# forged2.hwg: same size (1,033,594), sha256 9813d5b4f4e5f585dba06bacdf8a059375f2b6d156acbc81eae3daf6878ee3c4
```
`decode(forge(x))` reproduces the patched plaintext exactly (`round trip ... OK`). The two demo patches change only a
bit mask in a flash-controller helper and one SPI word, to keep the proof harmless; a real attacker would patch the
web login, add accounts or drop a backdoor, since every code byte is writable this way. Uploading the file through
the device's form (multipart field `filename`, action `upload`) was **not** performed — no device was used.

## Emulation Verification
- **Target**: bare-metal Freescale ColdFire V2 firmware (MCF52xx family, IPSBAR `0x40000000`, QSPI `0x40000340`,
  flash controller `0x40100000`); no kernel, no rootfs, no ELF binaries.
- **Level 1 (full-system QEMU) — not feasible.** `tools/emu/emu_boot_probe.py` on the XOR-decoded image returns
  `"arch": "unknown"`, `"outcome": "UnsupportedArch"` (exit 1), and QEMU has no MCF5282 machine model. The statistics in
  the same screenshot show why the upload handler itself cannot be exercised: it is not in the file (503 absolute
  call/jump targets fall into `0xFF` regions, including `main` at `0x05D43E`; zero references to the multipart/`.hwg` string pool).

  ![image](image/5_emulation.png)

- **Level 2 (user-mode, function-level) — vendor code executed under Unicorn 2.1.4, m68k CPU model M5208
  (ColdFire V2), big endian.** `poc/emu_cf_coldfire.py` maps the decoded image at its decoded offsets, plus SRAM,
  the driver's RAM area and the peripheral block, and runs **unmodified** vendor routines of the flash/QSPI driver
  block (idx 74): `0xE617C` / `0xE6192` (clear/set bit 3 of the flash-controller customer register at `0x4010000C`)
  and the QSPI transfer routine `0xE6046` (programs QAR/QIR/QMR, pushes a word into QDR, collects 4 words from QWR).
  Only the delay callee `0x4E1BC` is stubbed; QAR SPIF is preset and each QWR read returns the next modelled word.

  ```sh
  python3 poc/hwg_tool.py decode forged2.hwg forged2.dec.bin
  ~/.conda/envs/iotverify/bin/python poc/emu_cf_coldfire.py orig.dec.bin forged2.dec.bin     # exit 0
  ```

  Raw transcripts of the three runs are kept in `poc/evidence/` (`static_evidence.txt`, `unicorn_transcript.txt`,
  `level1_boot_probe.log`).

  ![image](image/4_emulation.png)

  | Routine | Original `.hwg` | Forged `.hwg` |
  |---|---|---|
  | `0xE617C` (8 insns) | code `72 f7`, CFMCUST `0xFF -> 0xF7` | code `72 ef`, CFMCUST `0xFF -> 0xEF` |
  | `0xE6192` (8 insns) | code `72 08`, CFMCUST `0x00 -> 0x08` | unchanged (`72 08`, `0x00 -> 0x08`) |
  | `0xE6046` (78 insns) | code `70 10`, `QDR<-0x10`, rx buffer `a0 a1 a2 a3` | code `70 5a`, `QDR<-0x5a`, rx `a0 a1 a2 a3` |

  **Observed**: (a) the public transform recovers executable vendor ColdFire code; (b) after re-encoding with the same
  key-less keystream, the patched code executes on the emulated target CPU and changes device-side behaviour, while
  the file keeps the size and structure of a vendor build. **Not verified**: acceptance of the forged file by the real
  device (its upload/updater code is not part of this `.hwg`), authentication required to reach the upload form, and
  downgrade behaviour. Status is therefore *partially confirmed*.

## Impact
**Conditional impact (pending hardware verification of device-side acceptance):** If the resident device-side updater
(not present in `.hwg`) accepts re-encoded `.hwg` images without an independent integrity/authenticity check, an
attacker able to submit an image could execute arbitrary ColdFire code and compromise stored web/SNMP/TLS credentials
and supervised physical I/O.
- **Primary CVSS (`7.2` `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`):** models an authenticated administrator uploading a
  modified `.hwg` over the HTTP upload form (`Upgrade only in http mode`; authentication requirement assumed as `PR:H`
  since the upload handler is outside the `.hwg`, or `9.8` `PR:N` if unauthenticated).
- **In-transit tampering scenario (`7.5` `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`):** an on-path attacker intercepting
  cleartext HTTP upload/version-check traffic (`AC:H`) when an operator initiates an upgrade (`UI:R`).

## Suggested Remediation
1. Sign every firmware package (e.g. RSA-2048/ECDSA P-256 over a SHA-256 digest of the decoded image plus version and
   product id) and verify it in a bootloader-protected, vendor-only public key before erasing or writing flash.
2. Drop the XOR obfuscation as a security measure; if confidentiality of the image is wanted, use a real cipher with
   a per-device key — but never as a substitute for the signature.
3. Serve and accept updates over HTTPS only, add an anti-rollback (minimum version) check, and stop linking the
   firmware download over plain HTTP.

## References
- Firmware URL: https://www.hw-group.com/files/download/fw/version/posdam2_3-9-1-7215.hwg
- Firmware ID: B05-10 (batch 05, tier C_restore; original verdict `NO_VERIFY`)

## Verification notes
Re-verified on the real file (read-only): SHA-256, size, the XOR formula (decoded image SHA-256
`8609dac23792515b6c8631081c1b5999d25538e1bc2a4bd39d1a03072a629c963`, identical to the original analysis), every
string/offset quoted above, the block-header structure and the call-target statistics. Corrections to the original
analysis report:
1. Offsets: the upload `<form ... action="upload">` is at `0x06C34B` (report: `0x6C28A`, which is the start of the
   page); `Invalid firmware file.` at `0x0B4ADF` (report `0xB4AC2` = page start); `Successfully uploaded` at
   `0x0B4A6B` (report `0xB49EA`); `Upgrade only in http mode` is at `0x0A3953` / `0x0E5108`, not near `0x5F874`.
2. The first bytes are not a ColdFire vector table ("PC=0xD2"): `00 00 20 00 00 00 00 d2 04` is a file-system block
   header, the first of 28; startup code begins at `0x19`.
3. The image is not "app code 0x0-0x6C000 + web bundle 0x70000+": code, web files and data blocks are interleaved
   over the whole 1 MB (code blocks are stored at e.g. `0xE5BD4`, `0x483F1`, `0x443CD`).
4. The `0xFF` regions are blocks absent from this `.hwg`, not "runtime relocation": 503 `jsr`/`jmp` targets lie in
   them and the multipart/`.hwg` string pool has zero code references. The report's chain
   "XOR -> CFM/QSPI flash programming -> reboot" is therefore an inference; only the driver primitives were found.
5. The report's crypto-constant offsets (MD5 `0x1B28`, SHA-1 `0x1B45`, TLS `0x2FE35`, PEM `0x30D80`) were not
   re-checked; they are not needed for the conclusion.

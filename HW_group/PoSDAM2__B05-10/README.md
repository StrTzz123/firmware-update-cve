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

## CVE Submission Summary
The HW group PoSDAM2 firmware update container (`.hwg`) protects its entire payload solely with a fixed, key-less XOR keystream and contains no digital signature in any header, block metadata or trailer. Unmodified vendor ColdFire routines decoded from original and re-encoded forged packages were executed under Unicorn, confirming that a modified image retains valid vendor structure and executable code. Because the resident HTTP upload handler and flash updater are omitted from the distributed `.hwg` image, final CVE eligibility hinges on hardware confirmation that the on-device updater performs no independent cryptographic verification before flashing.

- **Affected Product & Firmware:** HW group PoSDAM2 (Poseidon2 family), firmware 3.9.1 build 7215 (`posdam2_3-9-1-7215.hwg`, ColdFire V2 bare-metal).
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check).
- **Vulnerable Component / Function:** `.hwg` package format and vendor XOR transform (`plain[i] = cipher[i] XOR ((0x52 + 7*i) mod 256)`); web upload endpoint `POST /upload` (`multipart/form-data`) and resident flash updater.
- **Attack Vector & Preconditions:** Network HTTP upload by an authenticated administrator (`PR:H`, `AV:N/AC:L`) or on-path replacement of cleartext HTTP firmware transfers; end-to-end flashing conditional on the resident updater lacking a separate signature check.
- **Confirmed Impact:** Arbitrary modification and valid re-encoding of executable ColdFire code in a structurally valid `.hwg` package; CVSS 3.1 `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) models code execution and full compromise of device I/O and credentials upon flash.

## Summary
The firmware update package (`.hwg`) for the HW group PoSDAM2 is a partial flash image obfuscated solely with a
fixed, key-less XOR stream: `plain[i] = cipher[i] XOR ((0x52 + 7*i) mod 256)`. The container has no outer header,
trailer or manifest carrying a digital signature, and its 28 internal file-system block headers contain only
attribute and index bytes. The device-side HTTP upload handler, de-obfuscation routine and flash updater reside in
flash regions omitted (`0xFF`-filled) from this `.hwg` archive. If the resident updater performs no out-of-band or
fixed-offset cryptographic check beyond de-obfuscation and structural parsing, an authenticated operator (or an
on-path attacker replacing an unverified download) could re-encode modified ColdFire code into a structurally valid
`.hwg` archive. Function-level emulation under Unicorn confirmed that patched ColdFire instructions decoded from a
re-encoded forged package execute and alter register and peripheral behavior as intended.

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

**4. Static layout and update-handler scope.** The first 9 bytes (`00 00 20 00 00 00 00 d2 04`) are a file-system
block header rather than a ColdFire vector table, with startup code beginning at `0x19`; code, web files and data
blocks are interleaved across the entire 1 MB image. Decoded block headers carry only `[attr u24][00][idx u16][flag]["D2 04"]`
with no per-block length, CRC or signature field, and the file ends immediately with 9 bytes of `0x1A` padding after
the last block (no outer signature trailer). Visible certificate strings (`Public key certificate file, ext. *.crt`)
belong to the web UI TLS certificate import. **The HTTP upload handler (`POST upload`), the flash updater and the
device-side de-obfuscation loop are not among the blocks shipped in this `.hwg`**: 503 `jsr`/`jmp` targets (including
`main` at `0x05D43E`) fall into `0xFF` unshipped flash regions, and the multipart/`.hwg` string pool has zero code
references. The `.hwg` container itself is therefore demonstrably obfuscated only by a key-less XOR formula with no
signature envelope; any additional fixed-offset checksum or signature check enforced by the resident bootloader or
updater is external to this archive.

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
web login, add accounts or drop a backdoor, since every code byte is writable this way. Delivery to a device would
use the firmware upload form (multipart field `filename`, action `upload`).

## Impact
**Conditional impact (contingent on the resident updater's verification logic):** If the resident device-side updater
(not present in `.hwg`) accepts re-encoded `.hwg` images without an independent integrity/authenticity check, an
attacker able to submit an image could execute arbitrary ColdFire code and compromise stored web/SNMP/TLS credentials
and supervised physical I/O.
- **Primary CVSS (`7.2` `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`):** models an authenticated administrator
  uploading a modified `.hwg` over the HTTP upload form (`Upgrade only in http mode`; authentication requirement
  modelled as `PR:H`, or `9.8` `PR:N` if the upload endpoint permits unauthenticated access).
- **In-transit tampering scenario (`7.5` `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`):** an on-path attacker intercepting
  cleartext HTTP upload/version-check traffic (`AC:H`) when an operator initiates an upgrade (`UI:R`).

## Suggested Remediation
1. Sign every firmware package (e.g. RSA-2048/ECDSA P-256 over a SHA-256 digest of the decoded image plus version and
   product id) and verify it in a bootloader-protected, vendor-only public key before erasing or writing flash.
2. Drop the XOR obfuscation as a security measure; if confidentiality of the image is wanted, use a real cipher with
   a per-device key — but never as a substitute for the signature.
3. Serve and accept updates over HTTPS only, add an anti-rollback (minimum version) check, and stop linking the
   firmware download over plain HTTP.

## Emulation Verification
- **Target**: bare-metal Freescale ColdFire V2 firmware (MCF52xx family, IPSBAR `0x40000000`, QSPI `0x40000340`,
  flash controller `0x40100000`).
- **Static call-target coverage.** Analysis of the decoded image confirms that 503 absolute `jsr`/`jmp` targets
  (including `main` at `0x05D43E`) fall into `0xFF` regions omitted from the `.hwg` archive, with zero references to
  the multipart/`.hwg` string pool; the HTTP upload handler and flash updater execute from resident flash outside
  the shipped package blocks.

  ![image](image/5_emulation.png)

- **Function-level execution under Unicorn 2.1.4, m68k CPU model M5208 (ColdFire V2), big endian.**
  `poc/emu_cf_coldfire.py` maps the decoded image at its decoded offsets, plus SRAM, the driver's RAM area and the
  peripheral block, and runs **unmodified** vendor routines of the flash/QSPI driver block (idx 74): `0xE617C` /
  `0xE6192` (clear/set bit 3 of the flash-controller customer register at `0x4010000C`) and the QSPI transfer routine
  `0xE6046` (programs QAR/QIR/QMR, pushes a word into QDR, collects 4 words from QWR). Only the delay callee `0x4E1BC`
  is stubbed; QAR SPIF is preset and each QWR read returns the next modelled word.

  ```sh
  python3 poc/hwg_tool.py decode forged2.hwg forged2.dec.bin
  ~/.conda/envs/iotverify/bin/python poc/emu_cf_coldfire.py orig.dec.bin forged2.dec.bin     # exit 0
  ```

  Raw transcripts are kept in `poc/evidence/` (`static_evidence.txt`, `unicorn_transcript.txt`).

  ![image](image/4_emulation.png)

  | Routine | Original `.hwg` | Forged `.hwg` |
  |---|---|---|
  | `0xE617C` (8 insns) | code `72 f7`, CFMCUST `0xFF -> 0xF7` | code `72 ef`, CFMCUST `0xFF -> 0xEF` |
  | `0xE6192` (8 insns) | code `72 08`, CFMCUST `0x00 -> 0x08` | unchanged (`72 08`, `0x00 -> 0x08`) |
  | `0xE6046` (78 insns) | code `70 10`, `QDR<-0x10`, rx buffer `a0 a1 a2 a3` | code `70 5a`, `QDR<-0x5a`, rx `a0 a1 a2 a3` |

  **Observed**: (a) the public transform recovers executable vendor ColdFire code (decoded image SHA-256
  `8609dac23792515b6c8631081c1b5999d25538e1bc2a4bd39d1a03072a629c963`); (b) after re-encoding with the same key-less
  keystream, the patched code executes on the emulated target CPU and changes device-side behavior, while the file
  keeps the size (1,033,594 bytes) and structure of a vendor build.

## References
- Firmware URL: https://www.hw-group.com/files/download/fw/version/posdam2_3-9-1-7215.hwg
- Firmware ID: B05-10

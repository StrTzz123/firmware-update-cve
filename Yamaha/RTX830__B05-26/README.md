# Yamaha RTX830 — Embedded boot loader (`part3.bin`) performs no signature check on `rtx830.bin` containers (confirmed in QEMU), and `http revision-up` uses plain `http://` (update-handler code partially verified)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-494 (Download of Code Without Integrity Check), CWE-319 (Cleartext Transmission of Sensitive Information) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (conditional on unverified update-handler code lacking signature checks; see Summary & Verification notes) |
| Affected firmware | `rtx830.bin` — RTX830 Rev.15.02.33, build `Tue Jul 15 12:21:51 2025` (Enea OSE, ARMv7-A Cortex-A9 x2) |
| SHA-256 | 42fe457d60e630741ce0a61e66fd08750799bb6079f15e3f5f00129cb076d5a8 |
| Vendor | Yamaha |
| Firmware ID | B05-26 |
| Report date | 2026-12-29 |

## Summary

Disassembly and full-system QEMU execution of the boot loader embedded inside the Yamaha RTX830 firmware container (`rtx830.bin`, `part3.bin` v1.0.4) confirm that **the embedded loader performs no cryptographic signature, MAC, or public-key verification**: it checks only bit 2 of header byte `0x14`, inflates the main Enea OSE image (`part1.bin`) with standard DEFLATE, and jumps to the entry address at header `+0x10`, ignoring both the `CANZ3` header magic and the 35-byte header blob (`0x24..0x4b`). In QEMU (on the external-memory boot path with lab stub `rom.S`), the unmodified vendor loader boots both a patched/re-deflated container and a container with `CANZ3` + the 35-byte blob zeroed. In addition, the `http revision-up` string table embeds a plain-text `http://www.rtpro.yamaha.co.jp/firmware/revision-up/rtx830.bin` URL with no `https://` scheme literal.

*Evidence scope (`status: partially_confirmed`):* While the embedded `part3.bin` loader is closed-loop verified by disassembly and QEMU execution, three parts of the end-to-end network update chain remain unverified: (1) the update handlers inside the 86.9 MB monolithic OSE image `part1.bin` (`ht_firmware.c`, `tftpd.c`, `usbhost_ctx.c`, `ht_revision_up.c`) were inspected via diagnostic string tables rather than instruction-level code tracing (`part1.bin` includes OpenSSL `1.0.2q` `RSA_verify`/`EVP_VerifyFinal` and `-----BEGIN %s-----`, and prints generic strings such as `CANZONE` and `File validity test failed`, so absence of signature verification in those handlers is not yet proven at the instruction level); (2) the hardware mask ROM (outside `rtx830.bin`) was not examined; and (3) network HTTP download and non-volatile flash programming (`exec0`) could not be executed in QEMU due to the lack of an Armada 385 Ethernet/flash model.

## Vulnerability Details

### 1. Container layout (verified by re-unpacking the file, `poc/unpack.py`)

| File offset | Content |
|---|---|
| 0x000000 | 256-byte header: `+0x00` load address `0x00030000`, `+0x04` `0x052e52c0` (`= 256 + image size`), `+0x0c` `0x0081eebc` (`= offset of loader header`), `+0x10` entry `0x00030100`, `+0x14` `0x64`, `+0x18`/`+0x1a` `u16 15` / `u16 2` (`Rev.15.02`), `+0x20` `u32 33` (`0x21`, patch level `.33`), `+0x24` ASCII `CANZ3` + 35 opaque bytes |
| 0x000100 | gzip member 1 (`7,276,445` B) -> `part1.bin`, `86,921,664` B: monolithic Enea OSE kernel + application (`HTTPD`, `HTTPC`, `TFTPD`, update handlers), no Linux filesystem or ELF |
| 0x6f08a0 / 0x7ba08e | gzip member 2 (`4,020,334` B Web GUI texts) and `413,486` B raw GUI resources |
| 0x81eebc | 256-byte loader header: load `0x0f410000`, size `0x7788`, entry `0x0f410100` |
| 0x81efbc | gzip member 3 (`15,626` B) -> `part3.bin`, `30,344` B, embedded boot loader (`1.0.4`) |

### 2. The embedded vendor boot loader performs no authenticity check (`part3.bin`)

IDA Hex-Rays pseudocode of `part3.bin` (screenshot below; raw Capstone listing kept in `poc/evidence/loader_disasm.txt`, base `0x0f410100`): on both the external-memory path (`0x0f410660-0x0f410754`, selected when `[0x2400c] == 1`) and the internal-flash path (`0x0f410780-0x0f4107dc`, which reads from flash, likewise tests bit 2 of header byte `+0x14`, calls `0x0f4101c0`, and branches to `0x0f410724`), `part3.bin` tests bit 2 of header byte `0x14`, invokes `0x0f4101c0` (copy 256-byte header to `hdr[+0x00]`, inflate `[0x100, hdr[0x0c])` behind it), and jumps to `hdr[+0x10]`. No signature, MAC, or public key is checked in `part3.bin`, and neither `CANZ3` nor the 35-byte blob at `0x24..0x4b` is referenced anywhere in `part3.bin`. *(Note: what the on-SoC mask ROM checks before jumping into `part3.bin` lies outside `rtx830.bin` and was not examined.)*

![image](image/3.png)

### 3. Diagnostic strings in the `part1.bin` update handlers (static string evidence only; code untraced)

Within `part1.bin`, the diagnostic strings adjacent to `ht_firmware.c` (`Testing received file...`, `File is empty`, `MD5 Checksum is differ`, `Writing to Nonvolatile memory...` to `C:exec0`), `tftpd.c` (`Magic code is differ`, `Illegal Revision number`, `Keyword mismatch`, `File validity test failed`, plus adjacent token `CANZONE`), and `usbhost_ctx.c` name magic, MD5, keyword, and revision checks, and literal searches for `ucert`, `BEGIN PUBLIC KEY`, and `BEGIN CERTIFICATE` return 0 hits. However, because `part1.bin` also links OpenSSL `1.0.2q` (`RSA_verify` at `0x100E418`, `EVP_VerifyFinal` at `0x100668C`, format string `-----BEGIN %s-----`) and the handler functions themselves were not disassembled (their string references do not use simple literal-pool pointers), whether `File validity test failed` / `CANZONE` or `ht_revision_up.c` invokes any raw/DER key or proprietary header check remains unverified at the code level.

![image](image/1.png)

### 4. `http revision-up` uses a plain-text `http://` URL string

The string block of `ht_revision_up.c` (`0xED7CB8-0xED7E58`) contains the scheme literal `http://` (`0xED7D48`, before the invalid-URL message) with no `https://` literal, and the default URL `http://www.rtpro.yamaha.co.jp/firmware/revision-up/rtx830.bin` (`0xED7E18`). Related configuration strings include `http revision-up permit`, `http revision-up schedule`, `http revision-up url`, `operation http revision-up permit` (DOWNLOAD button trigger), and `http revision-down permit`.

![image](image/2.png)

## Proof of Concept

1. Split `rtx830.bin` read-only with Python `zlib` (`poc/unpack.py`).
2. Build a modified container with `poc/forge_tampered.py` (shown as `forge.py` in the formatted card `image/4_emulation.png`): replace the build timestamp at `part1.bin+0xbcac54` with `Tampered-Image-B05-26`, re-deflate member 1 with standard `zlib`, and update header word `0x0c` while leaving `CANZ3` and the 35-byte blob untouched.
3. Build a second container with `poc/forge_blob0.py` (shown as inline `python3 -I -` in `image/5_emulation.png`): zero `CANZ3` and the 35-byte blob (`0x24..0x4b`, 39 bytes changed).
4. Boot all three containers through the unmodified `part3.bin` loader in QEMU on the forced external-memory path.

![image](image/4_emulation.png)

Hypothetical network/import delivery (not executed; subject to the untraced update-handler code in Section 3): if `ht_revision_up` / `ht_firmware` / `copy exec` / USB import indeed enforce no signature check beyond format/MD5/revision fields (`+0x18`/`+0x1a` major/minor `15/2`, `+0x20` patch `33`; note that TFTP ROM update strings `rom.bin`/`romtable.bin`/`flrom.bin` belong to a separate ROM-update facility rather than `rtx830.bin`), an on-path/DNS attacker intercepting `http://www.rtpro.yamaha.co.jp/firmware/revision-up/rtx830.bin` when revision-up is triggered could supply a modified `rtx830.bin`.

## Emulation Verification

- **Level:** full-system QEMU (`qemu-system-arm` 10.2.1, `-M xilinx-zynq-a9 -cpu cortex-a9 -smp 2 -m 512M`, TCG) reusing the Armada 385 register-stub plugin (`mdio.c`) and minimal non-vendor startup trampoline (`rom.S`) from `emulation_evidence/`. Unmodified `part3.bin` is placed at `0x0f410100`, the test container in RAM at `0x0f600000`, and `[0x2400c] = 1` selects `part3.bin`'s external-memory boot branch.
- **Commands** (from the report root, see `poc/README.md` for full directory prep):
  ```sh
  mkdir -p _work/rootfs _work/emu/_work/rootfs
  python3 -I poc/unpack.py rtx830.bin _work/rootfs
  python3 -I poc/forge_tampered.py rtx830.bin _work/rootfs/part1.bin _work/sample_tampered.bin
  python3 -I poc/forge_blob0.py rtx830.bin _work/sample_blob0.bin
  cp emulation_evidence/{mdio.c,tick.h,release.h,twsi.h,usb.h,mdio.h,rom.S} _work/emu/
  cp _work/rootfs/part3.bin _work/emu/_work/rootfs/
  ( cd _work/emu && gcc -fPIC -O2 -shared -o _work/mdio.so mdio.c && clang -target armv7-none-eabi -march=armv7-a -c rom.S -o _work/rom.o && llvm-objcopy -O binary -j .text _work/rom.o _work/rom.bin )
  python3 -I poc/emu_boot.py _work/emu rtx830.bin _work/out/orig original
  python3 -I poc/emu_boot.py _work/emu _work/sample_tampered.bin _work/out/tampered tampered
  python3 -I poc/emu_boot.py _work/emu _work/sample_blob0.bin _work/out/blob0 blob0
  rm -rf _work
  ```
- **Observed:** `rtx830.bin` boots to `Core startup complete.` (144 OSE tasks). `sample_tampered.bin` is inflated and executed by `part3.bin`, printing `RTX830 Rev.15.02.33 (Tampered-Image-B05-26)` and reaching `Core startup complete.`. `sample_blob0.bin` produces byte-identical serial output and identical RAMLOG task records.

![image](image/5_emulation.png)

| Finding | Verification result |
|---|---|
| `part3.bin` external-memory branch checks only header bit 2 (`0x14`) + DEFLATE | **Confirmed dynamically** (`sample_tampered.bin` inflated and booted) |
| `CANZ3` magic + 35-byte blob (`0x24..0x4b`) ignored by `part3.bin` | **Confirmed dynamically** (`sample_blob0.bin` boots identically) |
| `part3.bin` internal-flash branch (`0x0f410780-0x0f4107dc`) uses same `0x0f4101c0` inflate helper | **Confirmed statically** by disassembly (not executed in QEMU; flash emulation incomplete) |
| `part1.bin` update handlers (`ht_firmware.c`, `ht_revision_up.c`, etc.) & hardware mask ROM | **Unverified / string-level only** (`status: partially_confirmed`; no Armada GMAC in QEMU) |

## Verification notes

Re-verified read-only against `rtx830.bin` (`sha256 42fe457d...`): 3 gzip members, string offsets (`poc/evidence/verify_offsets.log`), and `part3.bin` disassembly (`poc/evidence/loader_disasm.txt`). Corrections vs. `state/batch_05_reports/B05-26/report.md`:
1. Gzip member 3 (`part3.bin`, 30,344 B loader at `0x81efbc` with 256-byte header at `0x81eebc`) was identified; `0x822CC8` is its gzip CRC32/ISIZE trailer + 2 zero bytes.
2. Header `+0x0c` (`0x0081EEBC`) is the offset of the loader header used as `part3.bin`'s inflate bound.
3. `CANZ3` + 35-byte blob are unread by `part3.bin` (mask ROM and `part1.bin` handler code remain unverified).
4. `part1.bin` bundles OpenSSL `1.0.2q` (`RSA_verify` / `EVP_VerifyFinal`); update-handler checks were not disassembled.
5. CVSS calibration (`7.5` `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`, conditional under `partially_confirmed`): models an on-path/DNS attacker (`AV:N/AC:H/PR:N`) intercepting plain-HTTP `http revision-up` when triggered by an administrator or physical DOWNLOAD button press (`UI:R`), assuming `ht_revision_up` lacks signature checks (an unattended `http revision-up schedule` would be `UI:N` / `8.1`, while manual admin upload of a trojanized image would be `PR:H/UI:R` / `6.4`).

## Impact

*Conditional on the untraced `part1.bin` update handlers and hardware mask ROM also lacking cryptographic signature enforcement:* because `http revision-up` uses cleartext `http://` and the embedded `part3.bin` boot loader executes modified containers without checking any signature or `CANZ3` blob, an on-path network attacker intercepting an operator-triggered revision-up (`7.5` `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`) or an administrator uploading a modified image (`6.4` `PR:H/UI:R`) could potentially achieve persistent code execution in the monolithic OSE firmware. Confirming end-to-end exploitability requires disassembling the `part1.bin` update handlers (`ht_firmware.c` / `ht_revision_up.c`) or testing live update delivery on RTX830 hardware.

## Suggested Remediation

1. Sign `rtx830.bin` containers with an asymmetric digital signature (e.g. ECDSA P-256 or RSA-3072) and enforce verification in both the boot loader (`part3.bin` / mask ROM) and every update handler before writing non-volatile `exec0` flash.
2. Migrate `http revision-up` from plain `http://` to `https://` with strict TLS certificate validation and enforce monotonic anti-rollback checks.

## References

- Firmware URL: http://www.rtpro.yamaha.co.jp/RT/firmware/firmware.php?model=rtx830&rev=1502&step=3&bin=rtx830.bin
- Firmware ID: B05-26 (queue entry `cve_reports/_queue/B05-26.json`, verdict `NO_VERIFY`)
- Emulation record of the first boot: `emulation_evidence/README_run.md`; PoC and logs: `poc/`

# BDCOM 3310B EPON ONU (BD_3314) — the Boot ROM loads and executes a firmware image after key-less CRC-32 checks only (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); secondary CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `BD_3314_10.1.0B_63244_05052_2019.bin` (version 10.1.0B, header date 2019-05; VxWorks 5.5.1, MIPS32 big-endian, no Linux rootfs) |
| SHA-256 | `ee38ce80ad30e1c5e995982c5464d4d36d557ea75938b6843fcaf95b960e4ef8` |
| Vendor | BDCOM (Shanghai Baud Data Communication Co., Ltd.) |
| Firmware ID | B10-25 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The BDCOM 3310B EPON ONU Boot ROM loads and executes firmware images using only key-less CRC-32 checks, with no cryptographic signature, key, or version verification. Function-level emulation of the unmodified vendor loader confirmed that a tampered image with recomputed CRC values is decompressed into RAM and executed via the `jalr $a0` hand-off.

- **Affected Product & Firmware**: BDCOM 3310B EPON ONU (`BD_3314`), firmware 10.1.0B build 2019-05 (`BD_3314_10.1.0B_63244_05052_2019.bin`, VxWorks 5.5.1 MIPS32 BE; SHA-256 `ee38ce80ad30e1c5e995982c5464d4d36d557ea75938b6843fcaf95b960e4ef8`).
- **Vulnerability Type & CWE**: CWE-494 (Download of Code Without Integrity Check); secondary CWE-345 (Insufficient Verification of Data Authenticity). CVSS 3.1: 7.1 (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: Boot ROM loader `load_image()` (`0x8400AB60`, hand-off at `0x8400B168`) and self-update check `rom_update_check()` (`0x8401F4E0`).
- **Attack Vector & Preconditions**: Adjacent management-network attacker answers a Boot ROM cleartext, unauthenticated TFTP upgrade request (`copy tftp: flash:`) during an administrator-initiated update (`AC:H`, `UI:R`).
- **Confirmed Impact**: Execution of a modified firmware image without secrets or vendor compression tools, enabling persistent device compromise, traffic interception/tampering, and downgrade to vulnerable releases.

## Summary

The 3310B firmware is a proprietary `BDCO` v3 container: a 0x2040-byte header, 510 compressed blocks that expand to one 16.7 MB VxWorks
image, and an appended Boot ROM module. Nothing in it is signed, and the Boot ROM — the only component that validates and activates an
image — contains none of the usual cryptographic constants or key / certificate strings. Its loader `load_image()` (`0x8400AB60`) accepts an image when the `BDCO`
magic, two format flags, the low 16 bits of a CRC-32 of every block (compared with a table inside the header) and a running CRC-32 over
header + compressed stream (compared with a header field) match; it then jumps to the load address taken from that same header.
Emulation of the unmodified loader confirmed that an edited image with recomputed CRC values is **accepted — decompressed into RAM and handed off via `jalr $a0` (`0x8400B168`) — without any secret or the vendor's compressor**.
In `rom_update_check()` (`0x8401F4E0`), switch-type and hardware-version mismatches during a Boot ROM self-update are
reduced to a `(y/n)` prompt (the downstream flash-write helper `0x840214AC` was not traced internally). An attacker on the management network
who answers a Boot ROM cleartext TFTP upgrade request (`copy tftp: flash:`) can supply a modified image that passes `load_image()`; runtime
web (`/goform/UpdateFirmware`) and CLI upload handlers were not traced, though any image written to flash is later booted by `load_image()`
without version or anti-rollback checks.

## Vulnerability Details

### Container layout (file offsets, all big-endian)

| offset | content |
|---|---|
| `0x00`–`0x2F` | `BDCO`, type 3, load = entry = `0x80008000`, compressed length `0x50A983`, header size `0x2040`, version `0A 01 00 42` (= 10.1.0B), date 2019-05, field `0x20` = `15112C23`, **file CRC `0x24` = `CE0D7AEC`**, checksum-method flag `0x28` = 0, compression method `0x2C` = 1 |
| `0x30` | 512 × u16 block lengths (510 used, values up to `0x7031`) |
| `0x430`–`0x102F` | zero |
| `0x1030` | 512 × u16 **block CRC values** |
| `0x1430`–`0x202F` | zero; `0x2030`: image name `SYS` |
| `0x2040`–`0x50C9C2` | 510 proprietary-LZ blocks → `system.bin`, 16,683,232 bytes, VxWorks 5.5.1 MIPS32 BE |
| `0x50C9CB`–`0x58C9CA` | Boot ROM module `rom.bin` (512 KiB): reset vectors, nested `BDCO` header at +0x10, zlib stream at `0x510DFC` → Boot ROM application `bootstrap.bin`, 1,019,264 bytes, link base `0x84000000` |

Both integrity values were recomputed with `zlib` alone: every block CRC is the low 16 bits of the raw CRC-32 of the block bytes, and the
file CRC is the raw CRC-32 (polynomial `0xEDB88320`, no final xor) of `header[0x2040]` (bytes `0x24..0x27` zeroed) followed by all block
bytes (`poc/evidence/unpack.log`). The header has no field for a signature, key or certificate, and the Boot ROM application contains none
of the AES/DES/MD5/SHA constants and none of the usual key/certificate strings (`poc/evidence/static_verify.txt` [5]).

### The Boot ROM loader: `load_image(name, info)` at `0x8400AB60`

| address | check | on failure |
|---|---|---|
| `0x8400AC1C`–`0x8400AC74` | type (header +4) ∈ {1, 2, 3}; selects header size and CRC-table offset | `Error:  Unknow type.` |
| `0x8400AC88`–`0x8400AC90` | `*(u32*)header == 0x4244434F` (`BDCO`) | `Error:  %s is not a valid software image.` |
| `0x8400ACD8` | header +0x28 (checksum method) == 0 | `Error: Unknow checksum method.` |
| `0x8400ACFC` | `s4 = crc32(header, 0x2040, 0xFFFFFFFF)`: running CRC starts over the header (`$a0=buf, $a1=len, $a2=crc`) | |
| `0x8400ADA4`–`0x8400ADD4` | compression method (header +0x2C) ∈ {0, 1, 2}; block buffer `malloc(0x8400)` | `Error: Unknow compress method.` |
| `0x8400AE54`–`0x8400AE88` | per block: `crc32(block, len, 0xFFFFFFFF) & 0xFFFF == *(u16*)(header + 0x1030 + 2·i)` | `Error: Block checksum error.` |
| `0x8400AE9C` | `s4 = crc32(block, len, s4)`: running CRC over the **compressed** bytes | |
| `0x8400AEF4` | `decode_block()` `0x8400D0D4` → output at header +0x0C | `Decompress error` |
| `0x8400AFB0` | `s4 == *(u32*)(header + 0x24)` | `Error: Checksum error, calculated=%x, file=%x.` |
| `0x8400B168` | `jalr $a0` with `$a0` = header +0x08 | |

![image](image/1.png)

`crc32()` at `0x8402CE30` is the textbook table-driven CRC-32 (`crc = TBL[(crc ^ byte) & 0xFF] ^ (crc >> 8)`); its table at `0x840ECBA0` is
word-identical to the public polynomial-`0xEDB88320` table. Its only inputs are the buffer and its length — no key. The two CRC-16 routines
at `0x8402CE7C` / `0x8402CED0` have no `jal` caller in the Boot ROM (`static_verify.txt` [4]).

![image](image/2.png)

Nothing on this path compares a version, a model or a vendor identity: field `0x20` (`0x15112C23`) is copied into the info struct but never
compared, and the load address that is finally jumped to comes from the unauthenticated header itself. The CRC tables are static data at
`0x840ECBA0` and `0x840ECFA0`. The test `*(0x87FFFFF0) == "defl"` at `0x8400B0FC` is only a debug stop flag (printing `after decompessing,stop it`
when matched) and is not a precondition of the jump.

### The gate in front of a Boot ROM self-update: `rom_update_check()` at `0x8401F4E0`

`copy tftp: rom:` (Boot ROM CLI help: `rom: -- Copy file to system bootrom.`) passes the uploaded `rom.bin` to this function. It compares the
switch type (u16 at nested header +0x3E) and the hardware version (u8 at +0x2F) with the device's own values; on a mismatch it prints both
values, asks `Switch type is mismatch, do you want to continue(y/n)?` and continues on `y` / `Y` (return `-2` / `-3` otherwise). Its sole
caller (`0x84021918`) continues on rc 0 with `Please wait for update Bootrom...` and the flash write. The write itself was not traced
here; its "verify" message (`update Bootrom failed, verify not OK,offset:%d`) corresponds to a post-write read-back check.

![image](image/3.png)

### Update entry points and what each one verifies

| entry point | preconditions | verification of the image | status of this statement |
|---|---|---|---|
| Boot ROM CLI `copy tftp: flash:` (`tftp: -- Copy file from tftp server`, `flash: -- Copy file to system flash memory.`), then auto-boot / `boot` | Boot ROM console; cleartext TFTP without authentication | the CRC checks of `load_image()` | `load_image()` executed in Unicorn; the command is known from its CLI help strings and from the three callers of `load_image()` (`0x8401E95C`, `0x84025BB8`, `0x84025C80`) |
| Boot ROM boot line (`0x80  - use tftp to get boot image`, `$dev(0,procnum)host:/file h=# e=# b=# g=# u=usr [pw=passwd] f=#`) | access to the Boot ROM configuration | same loader | strings present; not executed |
| Boot ROM CLI `copy tftp: rom:` (self-update) | Boot ROM console; `Update bootrom is dangerous,do you want to continue(y/n)?` | `rom_update_check()` = `(y/n)` prompt on model / hardware mismatch | check function executed in Unicorn; caller `0x84021918` and strings read statically, flash write helper `0x840214AC` not traced |
| Runtime image: web `POST /goform/UpdateFirmware` (multipart form embedded in the device's own HTML pages), `/goform/UartUpdate`; CLI commands `upgrade`, `download`, `tftp:` | management login (not traced) | whatever writes flash, the image is loaded afterwards by `load_image()` | endpoint names, HTML form and command names found in `system.bin`; handlers not traced |

## Proof of Concept

`bash poc/reproduce.sh <vendor.bin> <scratch_dir>` (about 3 minutes; scripts described in `poc/README.md`).

1. **Unpack** (`unpack_bdco.py`): splits the container, inflates the Boot ROM application with `zlib` and expands the 510 blocks by executing
   the vendor decoder `0x8400D0D4` under Unicorn → `system.bin`.
2. **Craft** (`craft_images.py`): the decoder also accepts an *uncompressed* block — when the block length equals the u16 output length of its
   first two bytes plus two, the bytes are copied verbatim (`0x8400D174`). No compressor is needed, therefore: replace the CLI login prompt
   `Password: ` by `Pwn3d!!!: ` (same length; `system.bin` offset `0xD394B0`, a prompt string referenced by code at `0x8092D018` /
   `0x8092E79C`), re-encode the one 32 KiB block that holds it (block 423) verbatim, write the new block length into the table at `0x30` and
   adjust the total length at `0x10`. `tampered_stale.bin` keeps both CRC values, `tampered_blockcrc.bin` redoes only the block CRC
   (`95F6` → `A187`), `tampered_recrc.bin` also redoes the file CRC (`CE0D7AEC` → `845C4D6C`).
3. **Deliver**: answer a Boot ROM cleartext TFTP request while an administrator upgrades the firmware (`copy tftp: flash:`). Runtime management upload (`/goform/UpdateFirmware` / CLI) is an additional candidate path if its untraced runtime handler adds no extra signature check before writing flash.

Result of the vendor loader (`poc/evidence/emu_loader.log`):

| image | size | console | end state |
|---|---|---|---|
| `vendor_image.bin` | 5,294,531 | `Decompress 5286275 byte. Please wait system up...` | hand-off `jalr` → `0x80008000`; RAM = vendor image (sha256 `1b9a7356…0e23`) |
| `tampered_stale.bin` | 5,315,685 | `Error: Block checksum error.` (block 423) | rejected |
| `tampered_blockcrc.bin` | 5,315,685 | `Error: Checksum error, calculated=845c4d6c, file=ce0d7aec.` | rejected |
| `tampered_recrc.bin` | 5,315,685 | `Decompress 5307429 byte. Please wait system up...` | **hand-off `jalr` → `0x80008000`**; RAM = modified image (sha256 `df0f16bd…e84b`), `Pwn3d!!!: ` at `0x80D414B0` |

![image](image/4_emulation.png)

## Impact

An adjacent attacker who can answer a Boot ROM TFTP upgrade request (TFTP has no authentication and runs cleartext on the management network)
can supply a modified image that passes every check `load_image()` performs at boot: persistent control of the ONU, tampering with or
interception of the traffic it carries, and a foothold on the access network. Because `load_image()` never compares versions, an older release
with known vulnerabilities can be loaded as well. Runtime web (`/goform/UpdateFirmware`) and CLI upload handlers in `system.bin` were not
traced (and `system.bin` links general crypto/TLS library strings), so direct post-authentication runtime upload would achieve the same result
only if those handlers perform no additional pre-flash check (`CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = `6.8` for administrator upload).
Primary CVSS: `7.1` (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` — management network `AV:A`, active TFTP upgrade interception `AC:H`,
`PR:N`, administrator-initiated transfer `UI:R`, `C/I/A:H`).

## Suggested Remediation

1. Sign every release image with an offline vendor key (e.g. RSA-3072 / ECDSA P-256 over the SHA-256 of header + block stream) and verify the
   signature in the Boot ROM against a public key stored in the Boot ROM before any CRC or header field is trusted; refuse unsigned images.
2. Apply the same verification to every write path — `copy tftp:`, boot-line TFTP boot, `copy tftp: rom:`, web upload — over exactly the bytes
   written to flash, and fail closed. Keep the CRC values as transport checks only.
3. Replace the `(y/n)` prompt for model / hardware mismatches by a hard rejection, and add an anti-downgrade check (minimum version kept in
   protected storage).

## Emulation Verification

Function-level execution of the unmodified Boot ROM code under Unicorn 2.1.4 (MIPS32 BE) directly exercised the vendor verification logic. `bootstrap.bin` is mapped at its link
base `0x84000000` and the vendor functions run unmodified: `load_image()` `0x8400AB60` with `crc32()` `0x8402CE30`, the block decoder
`0x8400D0D4` and `strcpy`, and `rom_update_check()` `0x8401F4E0`. Stand-ins are limited to the boot-time environment and are listed in the
log: `open`/`read` serve the image file from memory, `malloc`/`free` is a free-list pool, the two `printf` wrappers and `putchar` render into
a buffer, two BSP hook wrappers, one board-init routine and one getter return 0, and two global pointers (`0x8413F580`, `0x840FA820`) point
to zeroed scratch memory. For `rom_update_check()` the device's switch type / hardware version and the console line reader are stand-ins.

```sh
~/.conda/envs/iotverify/bin/python -I poc/emu_loader.py    <scratch>/unpacked/bootstrap.bin <scratch>/images --json emu_loader.json
~/.conda/envs/iotverify/bin/python -I poc/emu_typecheck.py <scratch>/unpacked/bootstrap.bin <scratch>/unpacked/rom.bin --json emu_typecheck.json
```

Observed: loader results as in the table above (4 runs, 20–25 s each, 511 `read` calls: header + 510 blocks). `rom_update_check()` on the
vendor `rom.bin` (switch type `0x10E5`, hardware version `0x00`): matching device → rc 0 without a prompt; switch type `0x1234` + answer
`n` → prompt printed, rc `-2`; same mismatch + answer `y` → rc 0; hardware version `0x01` + `n` → rc `-3`, + `y` → rc 0.

| claim (static) | emulation result |
|---|---|
| `load_image()` checks only magic, two flags, block CRC-16-of-CRC-32 and file CRC-32 | confirmed: rejections reproduce the vendor messages `Block checksum error` (block 423) and `Checksum error, calculated=845c4d6c, file=ce0d7aec` |
| both CRC values are key-less and recomputable | confirmed: edited image with recomputed values reaches the hand-off `jalr` with the modified image in RAM |
| CRC-32 covers the header (0x24 zeroed) + compressed stream, not the decompressed image | confirmed: value `845c4d6c` computed by the vendor `crc32()` equals the `zlib` result written by `craft_images.py` |
| the decoder accepts verbatim blocks | confirmed: block 423 was copied unchanged (RAM equals the patched `system.bin`, sha256 `df0f16bd…e84b`) |
| model / hardware mismatch is only a `(y/n)` prompt in the Boot ROM self-update | confirmed for `rom_update_check()`: rc 0 after `y`, `-2` / `-3` after `n` |

![image](image/5_emulation.png)

## References

- Firmware URL: https://data.nag.wiki/BDCOM/Firmware/3310B/BD_3314_10.1.0B_63244_05052_2019.bin
- Firmware ID: B10-25
- Evidence: `poc/evidence/` (unpack.log, craft.log, emu_loader.log, emu_loader.json, emu_typecheck.log, static_verify.txt,
  bootrom_disasm.txt, spec_*.json), `emulation_evidence/README_run.md`

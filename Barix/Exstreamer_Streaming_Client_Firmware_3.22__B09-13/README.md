# Barix Exstreamer Streaming Client 3.22 — firmware update has no signature verification (forgeable 16-bit checksum only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-306, CWE-319 |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `streaming_client_kit_v322_20220308.zip` — Streaming Client V03.22, Bootloader V99.28, Updater module V01.01 |
| SHA-256 | `ce42f1eae05355104f98164549d7af2b63a475d6b5c22fcf7eeead9999ea5592` |
| Vendor | Barix |
| Firmware ID | B09-13 |
| Report date | 2026-12-29 |

## Summary
The Barix Exstreamer "Streaming Client" is a 16-bit real-mode x86 device whose firmware, updater module and
bootloader are distributed as plain module images. None of the components that accept an update — the
bootloader's HTTP upload page, its TFTP and Intel-HEX loaders and the in-app HTTP updater — verifies a
signature or any other key-bound value. The only integrity value in an image is a 16-bit additive checksum
that one 33-byte routine recomputes at every gate, so an attacker who changes arbitrary bytes can restore the
checksum in milliseconds and the unmodified vendor code then programs the image. An administrator who switches the device into bootloader mode (`GET /rc.cgi?L=uifloader.html&c=100`, gated by
the main application's optional HTTP Basic password when configured), a network attacker reaching a unit already
in bootloader mode (`UNIFULL.SPB` embeds no HTTP Basic strings, though its HTTP upload server was not executed
dynamically), or an on-path attacker intercepting the in-app updater's plain-HTTP download can supply a modified
module image with a recomputed 16-bit checksum. In Unicorn emulation, an image with a patched entry point and a
restored checksum passed every vendor gate up to the call of the flash routine (`0x4D9B`).

## Vulnerability Details

**Format.** Every module image starts with a 16-byte header (`poc/verify_static.log`, section 1):

| Offset | Meaning | `update_rescue/stream.rom` |
|---|---|---|
| +0 | `word0`: the checksum covers `16 * word0` bytes | `00 10` (4096 → 65536 bytes, the whole image) |
| +2 | version, BCD minor/major | `22 03` = V03.22 |
| +4 | 2-character type tag | `32 4b` = `2K` (`UP` updater, `XX` extension, `1E` bootloader) |
| +6 | entry IP | `2a 00` |
| +8 | length (LE32) | `2d 0f 00 00` |
| +12 | magic | `62 a7` = 0xA762 |
| +14 | checksum | `e1 ec` |

**Root cause.** The checksum is the whole "verification". The bootloader `update_rescue/UNIFULL.SPB` (V99.28,
63,488 bytes, SHA-256 `1c589f77…2fe6e`) contains a single integrity routine at file offset `0xAE03`
(identical copy at `0x6F54`):

```
AX = 0; CX = 4 * word0; do { AX += word[bx]; bx += 2; AX += word[bx]; bx += 2 } while (--CX);  /* 16*word0 bytes */
```

Callers continue only when `AX == 0`, i.e. the stored word at +14 is the negated sum of all other LE16 words.
No secret is involved: the range (`word0`), the type tag and the stored value all sit inside the
attacker-controlled image. The same 33 bytes are compiled into the updater module `rupdate.rom` (`0x9952`).

![image](image/1.png)

**Every update path relies on this one test** (`poc/verify_static.log`, section 2; offsets are file offsets):

| Path | Code | Decision |
|---|---|---|
| Bootloader HTTP upload `POST /rc.cgi`, multipart handler `0x2209…0x2944` | `0x2716–0x2745`: type tag at +4 against the expected type (error 7), `call 0xAE03` at `0x2739` (error 8) | upload aborted on error |
| same handler, end of upload | `0x2927` `call 0xAE03`, `0x292F` `call 0x4D9B` (flash routine) | only when `AX == 0` |
| TFTP receive | `0x6F18` `call 0x6F54`, `0x6F2D` `call 0x4D9B`; otherwise error sender `0xAC95` and reset `0x33D` | |
| Intel-HEX loader `0xA7B6…0xA885` | `0xA869` `call 0xAE03`, `0xA87C` `call 0x4D9B`; otherwise prints `CHECKSUM ERROR !!` (`0xBEEC`) | |
| In-app updater `rupdate.rom` V01.01 | routine at `0x9952`; called at `0x2D29` at the end of the firmware writer `0x2B58` and at `0x910E` in the flash page scan | |

![image](image/2.png)

**No cryptographic verification anywhere.** `rsa|sha|md5|sign|cert|crypt|digest|verif|aes|hash|https|ssl|tls|hmac|x509`
has zero hits in `UNIFULL.SPB`, `gold_unit/FBOOT`, `rupdate.rom`, `stream.rom`, `fs.bin`, `sg.bin`, `bclio.bin`,
`blserial.bin` and `config.bin` (the 8 hits in the Web UI pack `streamapp.cob` are words such as "signal"), and
no CRC32 polynomial constant exists in the bootloader, updater or application image. The serial rescue tool
whose source ships in the kit (`update_rescue/linux_mac/main.c`) has no verification logic either.

**Entry points and authentication boundaries.** The bootloader image embeds the upload form
(`<form enctype=multipart/form-data action=/rc.cgi method=POST>` at `0xB07E`, fields `target` and `file`) but no
`Authorization`, `WWW-Authenticate` or `401` string, whereas the main application `stream.rom` has all three
(`0xF3A0`, `0xF7F4`, `0xF80F`). The kit's help text states that in bootloader mode "the standard HTTP port 80 is
always used" (`uihupdate.html:13`), the application's update page enters that mode with a plain GET
(`uirupdate.html:2`: `/rc.cgi?L=uifloader.html&c=100`), and the application's optional HTTP Basic password is a
setup item that the Advanced page still offers to set (`update.ini:34`, `uiadvanced.html:564`). The in-app
updater builds its request from `%shttp://%s:%u` (`rupdate.rom` `0x9C1B`) — no TLS.

![image](image/3.png)

## Proof of Concept
Executed on the analysis server against the Update Kit only; no device was contacted. `<kit>` is the unzipped
`streaming_client_kit_v322_20220308.zip`, the scripts are in `poc/` (see `poc/README.md`).

**1. Forge an image** — overwrite the bytes at the firmware entry point with `EB FE` (`jmp $`: execution
never gets past the entry point) and restore the checksum:
```sh
python3 -I poc/forge_image.py <kit>/update_rescue/stream.rom 2a EBFE stream_forged.rom
# patched    +0x2a: fa 33 -> eb fe
# checksum   +0xe: 0xece1 -> 0x21f0
# forged     stream_forged.rom sha256 10d0420e31ce73350df4f64664098da7f4a74559637edf5f835db247bd9fb595
```
Four bytes differ from the vendor image (`+0xE`, `+0xF`, `+0x2A`, `+0x2B`) and everything a device checks is
valid again.

**2. Run the vendor's gates on it** — `poc/emu_gate.py` executes the unmodified code of `UNIFULL.SPB` and
`rupdate.rom` under Unicorn (x86 16-bit real mode):
```sh
~/.conda/envs/iotverify/bin/python -I poc/emu_gate.py <kit> poc/emu_gate_transcript.txt
```

| Image | `call 0xAE03` | POST handler `0x2708` | end of upload `0x2917` | TFTP `0x6F14` |
|---|---|---|---|---|
| vendor `stream.rom` | `AX=0` | error 0 | `0x4D9B` reached | `0x4D9B` reached |
| entry patched, checksum untouched | `AX=0xCAF1` | error 8 | not reached | rejected, reset |
| **entry patched, checksum restored** | **`AX=0`** | **error 0** | **`0x4D9B` reached** | **`0x4D9B` reached** |
| control: `rupdate.rom` (type `UP`) in a `2K` session | `AX=0` | error 7 | not reached | `0x4D9B` reached (no type test here) |

The type-tag test does work (control row), so the emulation is faithful; two stored bytes are all that separates
a modified image from the flash routine.

**3. Deliver it** — vendor procedure, *not* executed against a device or the emulator in this audit: reboot the
device into Bootloader mode with `GET /rc.cgi?L=uifloader.html&c=100`, then upload the forged module through
the bootloader page, which posts to `/rc.cgi`:
```sh
curl -F 'target=<target>' -F 'file=@stream_forged.rom' http://<device>/rc.cgi      # multipart POST, TCP/80
```
The second route is to answer the in-app updater's periodic plain-HTTP request (`update_url`) with a metafile
whose `VERSION` differs from the installed one (`rupdate_version.txt:21`).

## Emulation Verification
**Level 1 — full-system QEMU (replay).** The firmware is bare metal, not a Linux rootfs, so `emu_boot_probe.py`
answers `UnsupportedArch`. The earlier emulation pass (`emulation_evidence/README_run.md`) boots the unmodified
images on `qemu-system-i386` (`pc`, 486, TCG) with a GDB-stub board adapter that models the EEPROM, the timer and
the PCnet ring and maps the flash window. I re-ran that harness in a lab copy, changing only the lab path and
the GDB socket path (`emulation_evidence/agent_replay_20261229T003628Z/`): the bootloader hands off to `stream.rom`, the
device gets 10.0.2.15 by DHCP and answers eight HTTP requests with `200 OK`, byte-identical to the earlier
evidence. `/uiupdate.html` reports Firmware V03.22, Bootloader V99.28 and Updater module V01.01 — the versions
analysed here. Started on its own, `rupdate.rom` broadcasts "Starting automatic remote update process /
Downloading update meta file." and aborts because the sandbox has no update server.

![image](image/4_emulation.png)

**Level 2 — function-level emulation of the vendor gate code** (`poc/emu_gate.py`, Unicorn `UC_MODE_16`; the
16-bit real-mode verifier cannot run under qemu-user). No vendor instruction is patched: the module image is
mapped at CS=1000h so that IP equals the file offset, the bootloader data segment is reproduced (image from file
offset `0xAB86`), the image under test is registered in the download segment word `[0x6D74]`, and hooks only
record when control reaches `0x4D9B`, the error sender or the reset. The POST handler is entered at `0x2708`,
after the first block was copied into the RAM staging segment. The forged image is accepted on every gate; the
same image with the checksum left untouched is rejected with error 8 (table above).

![image](image/5_emulation.png)

| Static claim | Dynamic observation |
|---|---|
| `0xAE03` is a 16-bit additive sum over `16*word0` bytes | routine returns 0 for all seven official images and 0xCAF1 for a 2-byte patch |
| `0x4D9B` is reached only when the sum is 0 | observed on the POST handler, end-of-upload and TFTP code |
| the checksum is all that is needed to accept modified firmware | 4 changed bytes → `0x4D9B` reached on every gate |
| the update surfaces are HTTP on port 80 | main application answers 8× `200 OK`; updater announces its HTTP metafile download |

**Not verified dynamically:** an end-to-end upload to the bootloader's own HTTP server (its update-mode network
stack is not modelled, so step 3 of the PoC rests on static evidence and the vendor's documentation); the absence
of an `Authorization` check in practice (string evidence only); the updater's HTTP transaction (no update server
in the sandbox); the updater's version comparison (not disassembled).

## Impact
An attacker who can upload a checksum-adjusted image in bootloader mode — or who intercepts the in-app updater's
plain-HTTP fetch — can program arbitrary code as firmware. Because the firmware runs in 16-bit real mode without
privilege separation, this grants persistent full control of the device (audio streams, stored configuration, or
bricking recoverable only via serial rescue). Neither the bootloader upload handler nor its TFTP loader compares
version numbers; for the in-app updater, `rupdate_version.txt:21` states that updates trigger when `VERSION`
differs (the comparison operator itself was not disassembled).

CVSS: Primary score `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) models an authenticated administrator
switching `stream.rom` into bootloader mode (`GET /rc.cgi?L=uifloader.html&c=100`, when HTTP Basic auth is
configured) and posting a forged module to `/rc.cgi`. For an adjacent on-path attacker intercepting the in-app
updater's cleartext HTTP download, the conditional MITM vector is `7.5`
(`CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`); if a device is already in bootloader mode or left without an
application password (and `UNIFULL.SPB`'s lack of HTTP auth strings holds at runtime), the conditional network
vector is `8.1` (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).

## Suggested Remediation
1. Sign every module image (e.g. ECDSA P-256 or RSA-2048 over SHA-256) with a Barix key and verify the signature
   in the bootloader against a public-key hash compiled into the bootloader before any page is programmed or
   executed; keep the additive checksum only as a transport error check.
2. Serve updates over HTTPS with certificate validation and refuse file-set versions older than the installed one.
3. Require authentication for `rc.cgi`, the update page and the bootloader mode; disable TFTP write and the
   Intel-HEX loader on production units.

## Verification notes
Everything above was re-derived from the firmware ZIP (147 files, extraction verified byte for byte) with
`poc/verify_static.py`; its output is `poc/verify_static.log`. Differences from the batch analysis report
(`analysis_batch_09/runs/B09-13/report.md`; its batch triage category `NO_VERIFY` — meaning absence of cryptographic signature verification — is confirmed here at the gate-function level, while end-to-end flash programming remains unexecuted):
- Checksum range: the report says `8 × word0` bytes. The loop runs `4 × word0` iterations over two words, so
  the range is `16 × word0`. With the correct range all seven official images verify (`stream.rom`,
  `rupdate.rom`, `fs.bin`, `sg.bin`, `bclio.bin`, `xt05.bin`, bootloader module); the reported "mismatch" of
  `sg.bin`/`bclio.bin`/`xt05.bin` was an artefact of the wrong formula.
- Header layout: the version is at +2 (BCD); +6 is the entry IP, not the version. `compound.bin` starts with an
  `RST1 Seg:FFFF Off:0000 Len:00000000` marker record before its six payload records.
- Call site `0xA869` belongs to the Intel-HEX loader, not to the TFTP path; the TFTP gate is `0x6F18` (routine
  copy at `0x6F54`).
- The report could not locate the checks of the Web upload path: they are at `0x2739` (header test) and `0x2927`
  (end of upload) inside the multipart POST handler.
- The report left the updater's write path undisassembled: `rupdate.rom` carries the identical routine at
  `0x9952`, called at `0x2D29` after the firmware write and at `0x910E` in the page scan.
- Not established: the exact meaning of the `target` form field and the updater's version comparison operator.
- Emulation deviations from a real device: PC hardware instead of the Barix board (EEPROM, timer and NIC ring
  emulated through GDB-stub breakpoints, flash window in RAM, synthetic MAC 02:54:00:09:0d:01); no write to the
  emulated flash and no reboot into a modified image was performed.

## References
- Firmware URL: https://release.barixupdate.com/signed/legacy/streaming-client/streaming_client_kit_v322_20220308.zip
- Firmware ID: B09-13
- Evidence: `poc/verify_static.log`, `poc/emu_gate_transcript.txt`,
  `emulation_evidence/agent_replay_20261229T003628Z/fullsystem_transcript.txt`, `emulation_evidence/README_run.md`

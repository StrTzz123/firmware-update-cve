# PoC and evidence — BDCOM S2900-48P6X (B15-25)

Firmware: `BD_3954_interAptiv_2.2.0F_103119.bin` (sha256 `7c7516f7…64491`), a `BDCO` container: 0x2040-byte header,
57 RAR v3 chunks (VxWorks 6.5 MIPS32 BE image, `firmware.bin` sha256 `54155c1a…35c18`), a TLV tail and a 64-byte
ASCII-hex SHA-256 of everything before it. The only whole-image check in the firmware, `check_image()` at
`0x80266044`, compares the CRC-32 stored in TLV `0xC` with a key-less `crc32()` over the bytes before that TLV.

## Files

| file | purpose |
|---|---|
| `unpack_bdco.py` | `.bin` → 57 RAR chunks (`7z x -so`, length + CRC32 checked) → `payload/firmware.bin`, `payload/tail.bin` |
| `craft_images.py` | builds the 9 test images (edited TLV 1 with and without recomputed CRC, format errors, whole-file variants) |
| `verify_static.py` | container/TLV/digest cross-checks, callers and magic-compare sites, CRC table, public-key strings → `evidence/static_verify.txt`, `evidence/check_disasm.txt` |
| `emu_check_image.py` | Unicorn (MIPS32 BE) execution of the vendor `check_image()` + `crc32()` + `memcpy` on every test image |
| `make_shots.py` | renders `image/1.png` … `image/5.png` with `tools/shot/shot.py` from the evidence files |
| `mipsutil.py`, `inspect_image.py`, `find_refs.py` | small helpers for the flash image (runtime VA = flash offset + `0x80010000`): disassembly, strings, xrefs, pointer and `lui`/`addiu` references |
| `reproduce.sh` | unpack → craft → static checks → emulate (→ screenshots) |
| `evidence/` | `static_verify.txt`, `check_disasm.txt`, `emu_run.log`, `emu_results.json`, `fullsystem_codex_evidence.txt`, `spec_*.json` (shot.py inputs) |

## Reproduce

```sh
bash poc/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_15/bdcom/BD_3954_interAptiv_2.2.0F_103119.bin /tmp/B15-25 poc/evidence
```

Needs `7z` and a Python with `unicorn` + `capstone` (analysis server: `~/.conda/envs/iotverify/bin/python`);
about 3.4 s per CRC-protected image. Result of the emulation step:

| image | rc | meaning |
|---|---|---|
| `vendor_prefix.bin` (`file[0:0x6CA8BB]`) | 0 | accepted (`f868cdb4` = `f868cdb4`) |
| `tampered_nocrc.bin` | -4 | CRC32 mismatch (`f868cdb4` stored, `ed6abe94` computed) |
| `tampered_recrc.bin` | **0** | **accepted** (`ed6abe94` = `ed6abe94`) |
| `bad_magic_recrc.bin` | 2 | bad magic |
| `zero_version_recrc.bin` | 3 | format version 0 |
| `no_crc_tlv.bin` | 4 | no CRC TLV |
| `short.bin` | 1 | len < 0x2040 |
| `vendor_full.bin` / `tampered_full_resigned.bin` (whole file) | -4 | CRC range `file[0:0x6CAA7B]` ≠ stored value |

The emulation is function-level: the vendor code runs unmodified except that the unaligned `lw` at `0x80266224`
(stored CRC at `buf+0x6CA8B7`) is performed byte-wise, because Unicorn aborts unaligned word loads. It does **not** cover
the upload (`/goform/UpdateFirmware`, TFTP/FTP), the flash write or the reboot; the full-system QEMU attempts in
`../emulation_evidence/` never reached the web server or CLI.

# PoC and evidence — Planet SGS-6310-24P4X (B14-15)

Firmware: `FW-SGS-6310-24P4X_2.2.0F_118865.zip` (sha256 `02928bf6…55206`) → `SGS-6310-24P4X_2.2.0F_118865.bin`
(sha256 `1e2a62c9…170fe`), a `BDCO` container holding 54 RAR chunks (flash image, VxWorks MIPS32 BE) plus a TLV tail
whose last 64 bytes are the ASCII-hex SHA-256 of everything before them. The upgrade check
(`check()` `0x8028921c`, `sha_tail()` `0x80288f68`) verifies exactly that - no signature, no key.

## Files

| file | purpose |
|---|---|
| `unpack_bdco.py` | zip → `.bin` → 54 RAR chunks (`7z x -so`, length + CRC32 checked) → `payload/firmware.bin`, `payload/tail.bin` |
| `craft_images.py` | builds the 8 test images from the vendor `.bin` (edits + recomputed trailing digest) |
| `verify_static.py` | TLV tail, digest recomputation with `hashlib`, callers of `check()`, rc → message tables, constants |
| `emu_fw_check.py` | Unicorn (MIPS32 BE) execution of the vendor `check()` + tftpd rc dispatch on each test image |
| `reproduce.sh` | unpack → craft → emulate → write the evidence files (3–4 min, single core) |
| `mipsutil.py` | small helper for the flash image (runtime VA = flash offset + `0x80010000`): disassembly, strings, xrefs |
| `disasm_shots.py` | regenerates the `shot.py` specs of `image/1.png` and `image/2.png` |
| `evidence/` | `static_verify.txt`, `static_crosscheck.txt`, `emu_run.log`, `emu_results.json`, `check_disasm.txt`, `emu_boot_probe_rerun.log` |

## Reproduce

```sh
bash poc/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_14/planet/FW-SGS-6310-24P4X_2.2.0F_118865.zip /tmp/B14-15 poc/evidence
```

Needs `7z` and a Python with `unicorn` + `capstone` (on the analysis server: `~/.conda/envs/iotverify/bin/python`).
Expected result of the emulation step:

| image | rc | caller message |
|---|---|---|
| `vendor_original.bin` | 0 | (accepted) |
| `tampered_norehash.bin` | -8 | `TFTP:ios SHA256 fignermark is mismatch` |
| `tampered_resigned.bin` | **0** | **(accepted)** |
| `bad_magic_resigned.bin` | -3 | `TFTP:IOS siganature is wrong` |
| `no_aux_resigned.bin` | -4 | `TFTP:not find aux ver info` |
| `wrong_model_resigned.bin` | -6 | `TFTP:ios is not to be used the equipment` |
| `garbage_digest.bin` | -8 | `TFTP:ios SHA256 fignermark is mismatch` |
| `short.bin` | -2 | `TFTP:len too short to be a bin` |

The emulation is function-level: the vendor code runs unmodified except for five VxWorks task/memory-pool helpers and
`printf`, which are stubbed. It does **not** cover the HTTP/TFTP upload, the flash write or the reboot; the final
`curl -F file=@tampered_resigned.bin -F file_name=x.bin http://<switch>/goform/UpdateFirmware` step (after
`admin`/`admin` on a factory-default unit) is for the reader to run on hardware they own and was not executed here.

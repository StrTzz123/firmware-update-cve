# PoC — Yamaha SWX2210-8G firmware update without signature check (B05-27)

Everything here was derived from the vendor file `swx2210-8g.bin`
(sha256 `a3807a9730bdc10383ac7f37ebaff5a044a3f9fff4d95cb2d27c26ecadc0f965`), which is only opened read-only.
No vendor secret is used: the XOR key is public inside every firmware file, and the CRC32 is keyless.

| File | Purpose |
|---|---|
| `unpack.py` | Python stdlib only: removes the XOR layer (`dec[i] = raw[i] ^ raw[0x200 + i % 512]`), parses the QT08 header, verifies the CRC32 trailer, inflates the gzip member → `dec.bin`, `app.bin` |
| `forge.py` | Builds attacker images from the vendor file: patches the application image (`TAMPERED-B05-27`), re-compresses with stock zlib, sets Rev.1.02.15.00, recomputes the CRC32 trailer, applies the XOR layer → `forged.bin`, `forged_stale_crc.bin`, `forged_old.bin`, `forged_plain.bin` |
| `mips.py`, `disasm_annot.py` | capstone helpers for `app.bin` (MIPS32 BE, `VA = 0x80000000 +` file offset); annotated disassembly |
| `emu_firmup.py` | Unicorn (MIPS32 BE) execution of the vendor `firmup_check()` 0x80290540 and `firmup_exec(1)` 0x80291124 on a file placed in the download buffer; only printf/syslog/free, the flash routine and the reset calls are stubbed |
| `verify_static.py` | Re-derives the static evidence (key equality, header, trailer, call sites, string references, key-material search) → `evidence/static_checks.txt`, `evidence/disas_*.txt` |
| `make_shots.py` | Writes the `tools/shot/shot.py` specs for `image/1..5` from the real evidence files |
| `reproduce.sh` | Runs all of the above from a clean scratch directory |

## Reproduce

```sh
cd <report_dir>
bash poc/reproduce.sh /path/to/swx2210-8g.bin _work poc/evidence
# images (specs go to _work/shots):
~/.conda/envs/iotverify/bin/python -I poc/make_shots.py "$PWD" _work
for f in _work/shots/*.json; do python3 -I ~/FirmwareUpdateAudit/tools/shot/shot.py "$f"; done
rm -rf -- "$PWD/_work"
```

`unpack.py` and `forge.py` need only `python3 -I`; `emu_firmup.py`, `verify_static.py`, `make_shots.py`
need `~/.conda/envs/iotverify/bin/python` (Unicorn 2.1.4, capstone 5.0.6). The emulator exits 0 whenever it
ran to completion — the verdict is the vendor code's own behaviour (`VERDICT: WRITTEN TO FLASH` means the
flash routine 0x804d17a4 was called with the buffer; otherwise `NOT WRITTEN`).

## Expected results (`evidence/emu_*.log`)

| Input | Emulated state | Vendor code | Result |
|---|---|---|---|
| vendor file | running Rev.1.02.14 | CRC ok, `QT08`, `This is the latest revision` | not written |
| vendor file | running Rev.1.02.13 | `Found the new revision firmware` → Y → `rom_write(0, buf, 3591358)` | written (control) |
| `forged.bin` | Rev.1.02.14 | CRC 0xdba0ebc5 ok, `QT08`, `New Revision: Rev.1.02.15` → Y → `rom_write(0, buf, 3564924)` | **written** |
| `forged_stale_crc.bin` | Rev.1.02.14 | `Check CRC fail` | not written |
| `forged_old.bin` | revision-down 0 / 1 | `Do not allow to revision-down` / Y → `rom_write` | not written / written |
| `forged_plain.bin` | Rev.1.02.14 | XOR applied in place → `Check CRC fail` | not written |
| `forged_stale_crc.bin` | download-state word 1 | CRC step skipped → Y → `rom_write` | **written** |

## On a real device (not executed)

- `firmware-update execute` fetches the configured URL (default
  `http://www.rtpro.yamaha.co.jp/firmware/revision-up/swx2210-8g.bin`, plain HTTP): an on-path attacker or a
  spoofed DNS answer returns `forged.bin`; the administrator sees `New Revision: Rev.1.02.15` and answers `Y`.
- The Web GUI upload (after login) takes the file directly; a non-obfuscated container is accepted there too.

Full-system QEMU is not possible for this firmware (bare Nucleus PLUS image, Realtek RTL8380 board); the
earlier harness attempt is documented in `../emulation_evidence/README_run.md`.

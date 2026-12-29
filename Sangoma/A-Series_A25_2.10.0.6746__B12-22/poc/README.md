# B12-22 — reproduction material

Firmware: `2_10_0_6746_A25_firmware.z`, SHA-256 `c2497b44cd269e9f44ec5dc514e49866355354cac0136e84f45c7325195b0dc1` (read-only).
Everything runs offline on the server; no phone or vendor server is contacted. Paths below are relative to this directory.

## 1. Extract the CA private key and forge a device certificate (host tools)

```sh
bash forge_device_cert.sh <path>/2_10_0_6746_A25_firmware.z /tmp/b12_22_poc
```

| File | Purpose |
|---|---|
| `unpack_phon01mimg.py` | stdlib-only unpacker for the `PHON01MIMG` container: both `RFS1` volumes, `image.z`, `backup.mmiset`, and the `etc.tar.gz` members (`ca/ca.crt`, `ca/ca.key`, `defTrustCert/*`). Restores the obfuscated gzip magic `11 11`. |
| `forge_device_cert.sh` | runs the unpacker, shows that `ca.key` is the private half of `ca.crt`, signs a device certificate with it, verifies the chain against `ca.crt`, and shows that an unrelated key is rejected. Deletes the extracted key material afterwards. |
| `poc_output.txt` | real transcript of the last run (the content of `image/3.png`). |

## 2. Device-side use of the key (firmware code)

```sh
python3 -I unpack_phon01mimg.py <firmware.z> <outdir>          # -> <outdir>/x/image.bin
python3 -I make_static_evidence.py <outdir>/x/image.bin          # -> static_evidence.txt (image/2.png is an excerpt)
python3 -I xref_cert.py <outdir>/x/image.bin xref.txt            # string -> literal pool -> code references
python3 -I dis_annot.py <outdir>/x/image.bin <start_file_off> <end_file_off>   # annotated disassembly
```

| File | Purpose |
|---|---|
| `static_evidence.txt` | annotated listing: `sub_800a0790` (extract `/romfs/etc.tar.gz` → `/sflash/etc`), `sub_800a64b0` (called `certManager` in the report: `*.crt` / `*.key` under `/sflash/etc/ca`), `sub_800a66b0` (`certGenerate`: load CA cert + key, issue and verify the device certificate). |
| `make_static_evidence.py`, `dis_annot.py`, `xref_cert.py` | tools that produce it (capstone from the `iotverify` conda env). `image.bin` is linked at VA `0x80004000`. |

## 3. Full-system emulation of the vendor RTOS (QEMU, mipseb)

```sh
bash emu/rerun.sh <path>/2_10_0_6746_A25_firmware.z /tmp/b12_22_emu 90
```

One VM at a time, loopback only. Needs `qemu-system-mips` (10.2.1), `clang`, `llvm-objcopy`, `curl`, `ss` and the
`iotverify` conda env (python + capstone). Results go to `<scratch>/out/`:

- `extended/tty-buffer.log` — firmware console text read from guest RAM (the Malta UART stays empty);
  contains `Unable to open /romfs/etc.tar.gz` and `EPT initialization failed`.
- `extended/qemu.log` — `-d in_asm` trace; `grep -E '^0x800a0790:|^0x800a64b0:|^0x800a6528:'` shows that the
  firmware executed the `etc.tar.gz` extraction and the routine that consumes `ca/*.crt` / `ca/*.key`.
- `extended/probes.txt`, `extended/curl.rc` — `GET /` through the forwarded port: timeout, exit code 28.
- `malta-24Kf-unmodified/` — the unmodified image faults with a TLB load exception at `0x8000a5f4`.
- `build-check.txt` — SHA-256 of every derived file.

| File | Origin |
|---|---|
| `emu/boot_mips.py`, `refill.S`, `window.inc` | QMP stdio driver: load image, step timers, `pmemsave`, `ss`, HTTP probe, quit. The ROM stub maps the absent `0xFF400000` peripheral window and masks the Malta PIC. |
| `emu/mmio.py`, `diagnostic.py`, `spi.py`, `extended.py`, `flashread.S`, `flash.py`, `build.sh` | test-only adaptations applied to a copy of the image (Broadcom MMIO → RAM, larger log ring buffer, read-only flash model built from the update payload). |
| `emu/evidence.py` | validates the console ring-buffer metadata in the RAM snapshot and saves the text. |

What the emulator cannot do: the serial-flash chip / TFFS of the phone is not modelled, so `/romfs` and
`/sflash` never mount and the firmware never reaches `certGenerate`; the web server never starts.

The same methods were used for the recorded runs in `../emulation_evidence/` (`README_run.md`, 17:46–18:02 CST
and `rerun_glm/`, 19:25–19:33 CST on 2026-12-28).

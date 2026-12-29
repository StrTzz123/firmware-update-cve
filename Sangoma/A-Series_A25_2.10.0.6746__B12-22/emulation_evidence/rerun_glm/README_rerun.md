# B12-22 — repeat of the full-system emulation (report job, 2026-12-28 19:21–19:37 CST)

Purpose of the repeat: verify the recorded run in the parent directory (`README_run.md`) and capture first-hand
output for the report. Nothing was written outside the report directory; the firmware file was not modified.

## Environment

- host: this server (the job runs on the Tsinghua server itself; `ssh Tsinghua` is not configured here)
- QEMU 10.2.1, `qemu-system-mips -M malta -cpu 24Kf`, single TCG thread, 32 MiB (`environment.txt`)
- scripts: the recorded ones from `../replay-20261228-180154-3255184/`, now kept in `../../poc/emu/`

## 1. Build check

All 12 derived files were rebuilt from the firmware with identical SHA-256 values
(`build-check.txt`): `image.bin` `aff91c3b…`, `mmio.bin` `96e0953d…`, `diagnostic.bin` `ca385c68…`,
`spi.bin` `6424ae44…`, `nor.bin` `0906ec3e…`, `flash-test.bin` `38122d37…`, `extended.bin` `2764ca9a…`.

## 2. IotAgentQemu live harness

`harness_probe.json` / `harness_probe.log`: `emu_boot_probe.py --rootfs <RFS_HTML volume> --probe "GET /"`
→ `outcome: UnsupportedArch`, rc = 1. No VM is created on this branch.

## 3. Runs (one VM at a time; `vm.txt` of each run has start / reaped lines)

| run | start (CST) | image | result |
|---|---|---|---|
| 1 (`run1_*` not kept) | 19:22:34 | adapted copy, 90 s | same as the recorded run; console extracted only for the first snapshot (collector aborted on a missing directory — fixed for run 2) |
| 2 (this directory) | 19:25:02 | adapted copy, 90 s | `extended/`: 37,546 console bytes, HTTP probe exit 28 |
| `unmodified/` | 19:33:03 | **unmodified** `image.bin`, 3 s | TLB load exception at `0x8000a5f4` (address `0xFF400008`), stalls in the Malta boot ROM |
| packaged `poc/emu/rerun.sh`, 20 s | 19:36:38 | adapted copy | same console lines (`Unable to open /romfs/etc.tar.gz`, `EPT initialization failed`), HTTP exit 28 |

## 4. Files

| File | Content |
|---|---|
| `command.txt`, `vm.txt`, `netstat.txt`, `ss-http.txt`, `usernet.txt` | exact QEMU command line, VM start/reap, listening socket (`127.0.0.1:40477`, pid 1136654), user-network forward |
| `curl-command.txt`, `probes.txt`, `response.raw` (0 bytes), `curl.rc` (28) | `GET /` through the forwarded port |
| `guest-tty.log` | firmware console ring buffer read from guest RAM (QMP `pmemsave`, range `0x0085b2f0–0x01000000`), 37,546 bytes |
| `guest-5.txt` | how the ring buffer was located and validated (put/get indices, buffer pointer, capacity), byte matches of the backup volume |
| `trace_excerpt.txt`, `trace_hits.txt` | `-d in_asm` blocks showing `0x8007c0d0 → 0x800a0790` (`/romfs/etc.tar.gz` → `/sflash/etc`) and `0x8007c0d8 → 0x800a64b0` (the report's "certManager": `/sflash/etc/ca`, `.crt`), then `opendir` = NULL |
| `rerun_hashes.txt` | SHA-256 of `tty-buffer.log` and `qemu.log` |
| `build-check.txt`, `sample.sha256`, `environment.txt`, `harness_probe.*` | see above |

## 5. Limits

The serial-flash chip and TFFS of the phone are not modelled: `/romfs` is not mounted (`Unable to open
/romfs/etc.tar.gz`), `/sflash` is not created, so `certGenerate` (`0x800a66b0`) and the CA loader (`0x800a70cc`)
are never executed in the emulator and the key is never loaded there. The Broadcom Ethernet / voice peripherals
time out, the web server never starts, and the HTTP probe times out. The console text therefore does not prove
the key's use on a real device; that evidence is the firmware code (`../../poc/static_evidence.txt`).

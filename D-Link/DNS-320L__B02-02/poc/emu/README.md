# Full-system emulation of the DNS-320L update chain (B02-02)

Boots the vendor rootfs unmodified on `qemu-system-arm -M virt` and drives the vendor
`upload_firmware` on four images (console) and through the real web UI (lighttpd + `system_mgr.cgi`).
Raw logs of the recorded run (2026-12-29 02:53-03:00 CST) are in `evidence/`; `image/4_emulation.png`
and `image/5_emulation.png` of the report are rendered from `evidence/*_excerpt.txt`.

## Files

| File | Purpose |
|---|---|
| `run_vm.py` | driver: forges the images, builds the initramfs, boots QEMU (serial console + hostfwd 80), runs `guest_cli.sh`, performs the web login/upload, runs `guest_web.sh`, writes `out/run.json` |
| `build_initramfs.py` | newc initramfs = vendor rootfs + `/lab` (kernel modules, rdinit, guest scripts, NAND stand-ins, image pieces) |
| `start` | rdinit: proc/sys/devtmpfs, virtio modules, `egiga0` 192.168.0.32, console root shell via inittab, lab HTTPS PEM, `/sbin/reboot` logging shim, then `exec /sbin/init` |
| `guest_cli.sh` | in-guest: `upload_firmware -c auto`, then `-D -n firmware` for A) vendor image, B) edit without re-stamped words, C) forged image, D) forged image + extension entry |
| `guest_web.sh` | in-guest: state after the CGI-spawned updater (`upload_firmware -t`, flash log, partition md5) |
| `nand_on.sh` | installs the three stand-ins into `/sbin` (after the vendor boot) |
| `shims/{flash_eraseall,nandwrite,nanddump}` | NAND stand-ins: log each call to `/lab/nand/flash.log`, keep partition bytes in `/lab/nand/mtdN` |
| `payload/poc.sh` | the script carried in the extension entry of image D |
| `host_evidence.sh` | host-side: reproduce the four XOR words, forge/break/addext (log: `evidence/host_forge.log`) |
| `tools/make_shots.py` | rebuilds `evidence/*` and `image/*.png` from a run in `_work/emu/out/` |
| `evidence/` | raw `guest.log`, `console.log`, `driver.log`, `run.json`, QEMU command, annotated disassembly |

The image tools themselves are in `../fw_image.py`; the disassembly helper is `../disasm_annot.py`.

## Run

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH   # 7z, unsquashfs, openssl
cd cve_reports/D-Link/DNS-320L__B02-02
mkdir -p _work/emu/_work _work/emu/out
cp ~/FirmwareUpdateAudit/downloads/batch_02/dlink/DNS-320L_FW_v1.09b06.zip _work/emu/sample.fw
cp emulation_evidence/{unpack.sh,layout.sh,read_sq.py} _work/emu/out/    # Codex's unpack recipe
(cd _work/emu && bash out/unpack.sh && bash out/layout.sh)                # -> _work/emu/_work/rootfs
python3 poc/emu/run_vm.py --base _work/emu --poc poc                      # ~7 min, one VM
python3 poc/emu/tools/make_shots.py .                                     # refresh evidence + screenshots
rm -rf _work                                                              # scratch
```

Result of the recorded run (`evidence/run.json`): `"result": "ok"`, no QEMU process left.

## Lab adaptations (nothing in the vendor update chain is modified)

* **NAND**: the emulated board has no MTD device. After the vendor boot, `/sbin/{flash_eraseall,nandwrite,
  nanddump}` shadow the vendor tools in `/usr/bin` (first `PATH` entry). `nandwrite` copies the staged file
  to `/lab/nand/mtdN`; `nanddump` copies the requested byte range back, so the vendor read-back sees exactly
  what was "written". The real erase/write and a boot of the forged image are not exercised.
* **Kernel / hardware**: Debian `vmlinuz-6.1.0-50-armmp` instead of the vendor 2.6.31.8; board drivers do
  not load, no RTC, no MCU, no disks. `chk_io` and the `rtc` lines of `system_init` are skipped.
* **HTTPS**: `lighttpd` exits when `/etc/certificate_https_all.pem` lacks key + certificate; a two-day lab
  certificate is installed after `operate_auth`.
* **Watchdog**: `/mydlink/mydlink-watch-dog.sh` runs `reboot` when its cloud agents (`signalc`, `dcp`) do
  not come up, which happens on the emulated board. `/sbin/reboot` is replaced by a shim that logs the call.
* **Console**: `inittab` entry `ttyAMA0::respawn:-/bin/sh` gives the root shell used by the driver; guest
  results travel over a virtio-serial port, not the noisy console.
* **Web login**: the factory-default `admin` account has an empty password (`default/shadow`).

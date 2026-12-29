# B13-29 — PoC and reproduction (Netis MW5230 V2.2.39550)

All commands are run on the server from the report directory; every scratch file is written below `_work/`
(delete it afterwards). Needs `qemu-system-mips`, `unsquashfs`/`mksquashfs` (conda env `iotverify`), `dpkg-deb`, `curl`.

## 1. Build the attacker-crafted image (no key / no secret)

```sh
bash poc/emu/prepare.sh "/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_13/netis(MW5230_EU)-V2.2.39550.bin"
```

`prepare.sh` checks the sample hash, extracts the vendor rootfs (`unsquashfs -o 1440866`), runs
`poc/build_evil_image.py` (adds two lines to the boot script `etc/profile`, `mksquashfs`, updates the `r6cr` header
length and re-balances the 16-bit additive sum → `_work/evil.bin`, 10350416 bytes) and unpacks two Debian packages into
`_work/tools` and `_work/linux` (static BusyBox for MIPS and the matching Malta kernel modules: network, bridge,
RAM-backed MTD). Nothing is installed on the host.

## 2. Full-system emulation

```sh
python3 -I poc/emu/run_vm.py vendor     # vendor firmware + PoC on the update chain   (≈ 2 min)
python3 -I poc/emu/run_vm.py evil       # boots the rootfs extracted from evil.bin     (≈ 1.5 min)
```

`run_vm.py` builds the initramfs with `poc/emu/pack.py` (vendor rootfs unchanged + `/lab/*`), starts
`qemu-system-mips -M malta -cpu 24Kf -m 256` (argv saved in `_work/vm_*/qemu.cmd`, see `logs/`), drives the serial
console and the HTTP port forwarded to `127.0.0.1:<port>`. Guest PID 1 is a helper BusyBox (`poc/emu/init.sh`) that
prepares proc/devtmpfs/sysfs, the NICs, the bridge and a 16 MiB RAM flash (`mtdram`, preloaded with the vendor image,
aliased as `/dev/mtdblock1`, `/dev/mtdc1`, `/dev/mtdc2`), runs the vendor `/bin/flash default` and then `exec`s the
vendor `/sbin/init`, which runs the vendor boot script `/etc/profile` (boa, dnrd, udhcpd, miniigd …).

## 3. What the runs show (`logs/`)

| File | Content |
|---|---|
| `logs/vendor_console_1_checkupfile.txt` | `sh /lab/poc1.sh`: vendor `/tmp/checkupfile` rc=0 for the original image **and** for `evil.bin`; staged file byte-identical to `evil.bin` |
| `logs/vendor_console_2_web_upload.txt` | `POST /cgi-bin-igd/put_file.cgi` without credentials → boa → `cgitest.cgi` (RSA plug-in check fails, falls back to the firmware path) → `checkupfile` → `update_main` erases and writes both blocks ("wrote success") → reboot |
| `logs/evil_console_backdoor_and_negative_controls.txt` | rootfs extracted from `evil.bin` boots: `B13-29-PWNED … (/etc/profile)` on the console, `uid=0`; `checkupfile` also returns rc=0 for three single-byte-modified variants |
| `logs/qemu_*.cmd` | exact QEMU command lines |

## Files

- `build_evil_image.py` — image builder (also writes `evil_badsum.bin`, `evil_badroot.bin`, `evil_badkern.bin`: one payload byte flipped each, for reference).
- `emu/prepare.sh`, `emu/pack.py`, `emu/init.sh` — preparation, initramfs, guest PID 1.
- `emu/run_vm.py` — host driver (boot, serial console, HTTP upload, logs in `_work/vm_vendor/`, `_work/vm_evil/`).
- `emu/poc1.sh` (vendor firmware: verifier tests), `emu/poc3.sh` (crafted image: verifier negative controls) — typed at the console shell.
- `shots_static.py`, `shots_emu.py` — render `image/*.png` with `tools/shot/shot.py` from the real binary / console text.

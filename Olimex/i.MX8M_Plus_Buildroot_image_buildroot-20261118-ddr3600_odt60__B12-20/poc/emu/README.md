# B12-20 PoC — Olimex i.MX8M Plus, default root password `olimex`

All scripts use the server's standard tools (`gzip`, `dd`, `7z` and `debugfs` from the
`iotverify` conda env, `qemu-system-aarch64`, OpenSSH client). They only read the firmware; all
scratch goes to `<report_dir>/_work/`, which must be deleted afterwards.

## Reproduction

```bash
cd <report_dir>
bash poc/emu/extract.sh /path/to/buildroot-20261118-ddr3600_odt60_dbi.img.gz  # -> _work/
bash poc/emu/verify_static.sh      > logs_of_your_choice   # shadow hash = crypt('olimex')
bash poc/emu/boot_surface.sh                              # inittab / rcS / S50dropbear / interfaces
bash poc/emu/bootchain_check.sh                           # HAB IVT + U-Boot default boot path
python3 -I poc/emu/run_ssh_poc.py --work "$PWD/_work" --out "$PWD/_work/run"
python3 -I poc/emu/make_shots.py                           # README screenshots from logs/
rm -rf _work
```

## Files

| File | Purpose |
|---|---|
| `extract.sh` | gzip -> 192 MiB MBR image; partitions 1 (FAT16 `boot`) and 2 (ext4 `rootfs`); derives `_work/evk.dtb` and the 256 MiB `_work/evk.img` |
| `adapt_dtb.py` | Derives a device tree for QEMU's `imx8mp-evk` model from the vendor DTB (copy of `emulation_evidence/adapt_dtb.py`, 18 property changes) |
| `verify_static.sh` | Reads `/etc/shadow` from the ext4 partition and checks the hash with `crypt` and `openssl passwd` |
| `boot_surface.sh`, `bootchain_check.sh`, `ivt.py` | Boot-time exposure of dropbear; i.MX HAB IVT / U-Boot boot path |
| `run_ssh_poc.py` | Boots the image once (unmodified rootfs, `snapshot=on`), forwards guest port 22 to `127.0.0.1:<port>`, logs in as root with `olimex` via `SSH_ASKPASS`, runs the wrong-password control, writes into rootfs and boot partition, logs in on the serial console, powers off |
| `askpass_good.sh`, `askpass_bad.sh` | `SSH_ASKPASS` helpers (default password / wrong password) |
| `make_shots.py` | Renders `image/*.png` from `logs/` with `tools/shot/shot.py` |
| `logs/` | Captured output of the runs quoted in the README (two full-system runs, static checks, `emu_boot_probe.py`) |

`run_ssh_poc.py` prints `ALL_STEPS_OK` and writes `run.json`, `console.log`, the three `ssh_*.log`
files and `serial_login.log` into `--out`. Standard library only; run it with `python3 -I`.

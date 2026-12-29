# B08-24 - Solar-Log Base 6.4.3_178 - reproduction helpers

Firmware: `firmware_base_6.4.3_178_20261103.bin`
sha256 `59d4d7cc850c352755b908b8f872ab71fd81566a4aa4c35c6fa1a5e10e74b9c6`

All scripts only read the firmware file and write into a scratch directory given on the command line.
Nothing here contacts a real device.

## Static verification (stdlib + ubireader)

```sh
# container parser: gzip member -> records [u8 n][name][u32 LE size][payload XOR 0xd3], 1850-byte trailer
python3 -I poc/unpack.py <firmware.bin> <scratch>

# independent re-read of the two UBIFS images through the ubireader API (no extraction tree):
# prints the package layout, every file quoted in the report with mode/owner/size/sha256, the
# active sshd_config lines, the rc5.d boot order and every occurrence of the password literal
~/.conda/envs/iotverify/bin/python -I poc/verify_static.py <firmware.bin> <scratch/out>
```

Recorded output of the second command: `poc/verify_static.log`.

## Dynamic verification (full-system QEMU)

```sh
sh poc/run_emulation.sh <firmware.bin> <scratch>
```

1. unpacks the package and extracts `root.ubifs` / `slcore.ubifs` (`ubireader_extract_files`, conda env),
2. builds two lab initramfs archives from them (`emu/build_initramfs.py`; vendor files byte-identical,
   modes/owners from the UBIFS index, plus `/lab/start` = mount proc/sys/devtmpfs and `exec /sbin/init`):
   - `boot_pristine.cpio`   - vendor root + slcore (control)
   - `boot_dropshadow.cpio` - the same archive minus `etc/shadow` (trigger; `emu/cmp_initramfs.py` shows
     that this is the only difference),
3. boots each one with the vendor kernel and DTB on `qemu-system-arm -M mcimx6ul-evk -m 512M -accel tcg`
   (`emu/vm_run.py`, one VM at a time, always terminated) and, once the vendor boot has reached
   runlevel 5 and sshd answers, tries one password login `ssh -p <port> root@127.0.0.1` through a slirp
   hostfwd with the hard-coded default, then with a wrong password.

Results land in `<scratch>/run_control/` and `<scratch>/run_trigger/`
(`console.log`, `qemu.cmd`, `ssh_default_pw.txt`, `ssh_wrong_pw.txt`, `run.json`).
Needs about 10 minutes on the server (two boots, ~250 s each under TCG).

## Screenshots

```sh
python3 -I poc/make_shots.py --unpack <scratch> --runs <scratch> --out image
```

Renders `image/1.png` .. `image/5_emulation.png` with `tools/shot/shot.py` from the extracted files
and the captured run logs (nothing is typed by hand).

# B10-11 — PoC and evidence

Target: `tisdk-base-image-am64xx-sr-som.rootfs.wic.xz` (SolidRun ClearFog AM64X SR-SOM, aarch64).
All scripts use the Python standard library / bash only; nothing touches the firmware file (read-only).

## 1. Unpack (read-only)
```sh
xz -dc tisdk-base-image-am64xx-sr-som.rootfs.wic.xz > image.wic
python3 unpack_wic.py table image.wic                      # MBR: p1 FAT16 boot, p2 ext4 root
python3 unpack_wic.py carve image.wic parts                # parts/p1_vfat.img, parts/p2_ext4.img
debugfs -R "rdump / rootfs" parts/p2_ext4.img              # symlinks are kept (7z would break them)
7z x -oboot parts/p1_vfat.img                              # tiboot3*.bin, tispl.bin, u-boot.img, uEnv.txt
```

## 2. Static evidence
```sh
bash verify_static.sh <rootfs> <boot>                      # images 1 and 2 (logs/verify_static.txt)
python3 fit_nodes.py <boot>/u-boot.img <boot>/tispl.bin    # no signature nodes (logs/verify_fit_uboot.txt)
```

## 3. Full-system emulation (QEMU, TCG — no KVM for aarch64 on this server)
```sh
emu/vm_launch.sh /tmp/b10-11/r2 <rootfs>/boot/Image-6.6.58-ti-01497-ga7758da17c28-dirty <image.wic> 22312 23312
emu/wait_services.py 127.0.0.1 23312 22312 150         # wait for telnetd (23) and dropbear (22) banners
python3 emu/login_poc.py --telnet-port 23312 --ssh-port 22312 --out-dir out
python3 emu/control_poc.py --telnet-port 23312 --out-dir out   # negative controls (-B / -w)
emu/vm_quit.sh /tmp/b10-11/r2                          # stops only this run's VM
```
`login_poc.py` logs in over telnet by sending just `root<CR>` (no password) and over SSH with the host's OpenSSH
client (`Authenticated ... using "none"`, no password prompt), then runs the evidence commands and mounts the
boot partition. `control_poc.py` starts two extra dropbear instances from that shell (without `-B`, and `-B -w`).
One VM at a time; the guest can only reach the host loopback (`restrict=on`).

## 4. Evidence files (`logs/`)
| file | content |
|---|---|
| `vm_launch_r2.txt`, `wait_services_r2.txt`, `vm_quit_r2.txt` | exact QEMU command line, service readiness, shutdown |
| `login_poc_r2.log`, `result.json` | PoC run: per-step results and command outputs |
| `telnet_session.txt`, `ssh_session.txt`, `ssh_keepalive.txt` | raw transcripts (telnet IAC bytes removed) |
| `control_poc_r2.log`, `control_session.txt`, `control_result.json` | negative controls |
| `verify_static.txt`, `verify_binaries.txt`, `verify_pam_opkg.txt`, `verify_fit_uboot.txt`, `wic_table.txt` | static evidence |
| `excerpt_*.txt` | the exact text rendered into `image/*.png` (built by `emu/make_excerpts.py`) |

The journal timestamps inside the guest ("Oct 09") come from the unsynchronised emulated clock.

# poc — B05-06 Epiphan Pearl Mini 4.24.7

Reproduces the report's Emulation Verification section on the Tsinghua server (QEMU with KVM,
`mkfs.ext4`, `debugfs`, `curl`; Python 3.11 stdlib only):

```sh
bash poc/reproduce.sh [firmware.bfrm]     # default sample: downloads/batch_05/epiphan/...G3.bfrm
```

| File | Purpose |
| --- | --- |
| `build_poc.py` | builds `b05-06-poc.bfrm` (official members byte-identical except a one-byte change in `bootlogo.ppm` with its MD5 line recomputed, plus an **unlisted** `up2date.post`) and the negative control `b05-06-control.bfrm` (modified `bootlogo.ppm`, stale official MD5) |
| `mkdisk.py` | MBR disk: 1 GiB ext4 `EPIPHAN_BOOT` partition with the stock members, both packages and the lab files; 256 MiB blank root partition |
| `run_vm.py <boot1\|boot2> <work> <out>` | boots the vendor bzImage once (q35/KVM, `restrict=on` network, port 80 → 127.0.0.1), saves `console.log`, `qemu.argv`, HTTP probe and `ss` output, terminates its own VM |
| `boot.cfg`, `lab.sh` | lab hook: the stock initramfs `/init` sources `boot.cfg` (line 166); it starts `lab.sh` in the vendor root, which waits for `sysinit.done` and runs the vendor `/sbin/up2date` on the packages (boot 1) or prints the state after activation (boot 2) |
| `readback.py` | host-side `debugfs` listing of the boot partition and sha256 comparison of `/dev/sda2` with the package's `rootfs.sfs` |
| `extract_initramfs.py`, `cpio_dump.py` | static helpers: decompress the bzImage, list the kernel config, extract the built-in initramfs (`/init`, `init.cfg`) |
| `collect_evidence.py <report_dir>` | copies `_work/repro` into `emulation_evidence/up2date_run/` and writes the `shot.py` specs |

The payload of `up2date.post` only prints its identity and writes the marker file
`/boot/b05-06-poc-post-ran.txt`. Scratch goes to `<report_dir>/_work/repro`.

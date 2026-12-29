# PoC — B03-25 Milesight NVR 78.9.0.19-r9 (CRC32-only firmware update)

All tools need only the Python 3 standard library (plus `capstone` for `xref_update.py`) and the host's
`qemu-aarch64`, `gcc`, `unshare`. The vendor files are only read.

| File | Purpose |
|---|---|
| `msf_tool.py info <image>` | parse the 0x800-byte index area; recompute every partition CRC32 |
| `msf_tool.py unpack <image> <dir>` | split the six partitions, decompress the rootfs tar |
| `msf_tool.py rootfs <image> <dir>` | extract the rootfs with the original file modes (needed for the emulator) |
| `msf_tool.py restamp <in> <out>` | rewrite the six CRC32 values of a modified image (no key needed) |
| `forge_poc.py <image> <dir>` | build `tampered-norestamp.bin` (stale CRC) and `forged-crc-only.bin` (modified + restamped) |
| `xref_update.py <rootfs>/opt/app/bin/update` | list the call sites of UPFW_verify / crc32 / md5 over the whole `.text` |
| `emu/run_emulation.sh` | run the unmodified vendor updater on the three images under qemu-aarch64 (see below) |
| `emu/make_jail.sh`, `emu/jail_exec.py`, `emu/xl.c`, `emu/case.sh`, `emu/env_device.txt` | jail: stand-in eMMC/U-Boot env, exec trampoline, capture script |
| `emu/output/` | captured outputs of the runs quoted in the report |

## Reproduce

```sh
FW=MSFImage_78.9.0.19-r9            # from MSFImage_78.9.0.19-r9.zip
python3 msf_tool.py info  $FW
python3 msf_tool.py rootfs $FW rootfs
bash emu/run_emulation.sh rootfs work $FW        # builds work/xl, work/rootfs (jail), work/pocimg; logs in work/out
```

`run_emulation.sh` runs three cases of `update -u <image>` inside `unshare -Urmn --kill-child` + chroot:

| case | image | expected |
|---|---|---|
| R1-genuine | vendor image | CRC ok, kernel/rootfs/logo written to the stand-ins |
| R2-tampered | one string changed in `cmd`, CRC left stale | `check_img_crc cmd failed`, nothing written |
| R3-forged | `cmd`, `ker`, `fs` changed, CRC32 restamped | accepted, forged kernel written, rootfs with `S99pwned` unpacked |

The vendor updater always exits with status 0; read its output (`case.sh` prints stdout, then stderr).
In this jail both R1 and R3 end after the kernel, filesystem and logo partitions with
`nand_flash_write_file unkown parttition faild!` — the stop is independent of the image content (the genuine
image stops at the same point; the cause was not investigated).

## What is emulated and what is stand-in

* Real: `/opt/app/bin/update`, `/bin/busybox`, glibc 2.30, the CRC32 checks, the tar
  extraction, the file writes to `/dev/mmcblk1pN`.
* Stand-ins: `/dev/mmcblk1p2` (synthetic U-Boot environment, 2 × 256 KiB with CRC32), `/dev/mmcblk1pN`
  (plain files), `/proc/partitions` (plain file), `mkfs.ext4` (no-op) and `mount -t ext4` (tmpfs instead
  of ext4 — not permitted in a user namespace), busybox applet links replaced by `#!/tmp/xl …` trampoline
  shims (qemu-user cannot exec guest ELFs from a guest process).

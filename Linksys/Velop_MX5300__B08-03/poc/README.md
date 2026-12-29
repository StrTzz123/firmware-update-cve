# B08-03 — Linksys Velop MX5300 1.1.10.208526: PoC and lab

```
forge_linksys_img.py ORIGINAL.img OUT-restamped.img [--stale OUT-stale.img]
    Forge a firmware image that passes /usr/sbin/fwcc verify_signature: changes /etc/version inside
    its UBIFS data node (node CRC32 recomputed) and rewrites the 8-byte checksum of the ".LINKSYS."
    trailer (bytes 33-40 = POSIX cksum of everything before the last 256 bytes).
    Output sha256 c2d059c92e2837f147efa7d09f597b1e9ad0d0c11b861ed33fdf177b47bc7b91; 22 bytes differ
    from the stock image. --stale writes the control copy that keeps the stock checksum 5272FD9A.
emu/build_and_run.sh [run-output-dir]      # host: unpack, forge, pack the initramfs, boot, run the PoC
    Env: FW (stock image), KDIR (~/datasets/kernels/arm_virt), POC_SKIP_GATE=1 (only section 5).
    Scratch: <report_dir>/_work (delete afterwards). Needs qemu-system-arm, cpio, cksum, curl and
    the conda env iotverify (ubireader) in PATH.
emu/launch.py --work <_work> --out <run dir>   # starts QEMU, probes GET /, stops at "=== LAB POC END ==="
emu/entry.sh        rdinit: virtio modules, NIC rename to br0, starts observe.sh + poc.sh, exec /sbin/init
emu/poc.sh          guest PoC transcript (see README "Emulation Verification"); stdout = lab.poc port
emu/www/serve.sh    fake "Linksys update server": logs request lines, answers /api/v2/fw/update with
emu/www/fw_update.json (version 9.9.99.999999, download_url -> this server) and everything else with the image
emu/make_transcripts.py <run dir> <emulation_evidence> <run name> gate|ota   # transcripts + raw-log copy
make_shots.py --rootfs <ubifs root> --evidence <emulation_evidence> --images <image> [--only static|emulation]
```

Full-system recipe (ARMv7, uClibc, platform bronx): `qemu-system-arm -M virt,highmem=off -cpu cortex-a15
-m 960M -kernel vmlinuz-6.1.0-50-armmp -initrd <vendor rootfs cpio.gz + /lab cpio.gz> -append
'rdinit=/lab/entry.sh rootfstype=ramfs'`. The firmware's lighttpd answers after ≈125 s. Nothing in the
vendor rootfs is modified; the PoC calls the vendor `fwcc`, `update` and `fwupd` as they are.

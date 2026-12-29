# Emulation lab (B08-10)

Builds a bootable lab from the vendor rootfs and drives the firmware-update PoC. Nothing here is
vendor code; vendor files stay byte-identical (only `/etc/inittab` gets two lab lines appended).

```
7z x FW2_6_0-HW_2_X_X_HW_3_X_X-sL.zip            # -> spaceLYnk-2.6.0_hw2.xx_hw3.xx.img
tail -c +1637826 spaceLYnk-2.6.0_hw2.xx_hw3.xx.img | gunzip > payload.tar   # data segment = tar rootfs
mkdir rootfs && tar -xpf payload.tar -C rootfs    # vendor rootfs (read-only use)

clang --target=armv7-linux-gnueabihf -march=armv7-a -nostdlib -static -fuse-ld=lld \
      -o module module.S                          # finit_module loader (stdin -> module)
python3 mkinit.py payload.tar initrd.cpio . ~/datasets/kernels/arm_virt/modules
python3 -c "open('kernelpart.img','wb').write(b'\xff'*16*1024*1024)"     # "eMMC kernel partition"

python3 ../make_forged_image.py spaceLYnk-2.6.0_hw2.xx_hw3.xx.img forged.img
sh ../fwsplit_check.sh rootfs spaceLYnk-2.6.0_hw2.xx_hw3.xx.img forged.img          # Level 2
python3 run_poc.py --lab . --img forged.img --out run1                              # Level 1
```

| File | Purpose |
|---|---|
| `init` | rdinit: loads virtio modules, mounts a tmpfs as rootfs partition, copies the vendor rootfs there, `switch_root` into the vendor `/etc/preinit` |
| `lab.sh` | run from inittab after rcS: aliases `/dev/mmcblk0p1` to the virtio disk, prints its MD5, starts `watch.sh` |
| `watch.sh` | observer for the rootfs rewrite (printed nothing in the recorded run) |
| `mkinit.py` | packs `payload.tar` + lab overlay into `initrd.cpio` |
| `run_poc.py` | boots QEMU, runs the six HTTP steps, saves `http.txt`, `console.log`, `result.json`, `kernel_partition.json` |
| `ljlist.lua`, `kgc2.lua`, `kgc_write.lua` | LuaJIT 2.0 bytecode lister / constant dump, run with the vendor `luajit` under `qemu-arm -L rootfs` |

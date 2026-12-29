#!/usr/bin/env bash
set -eu
cd "$BASE"
{
  date -Is; uname -a
  qemu-system-mips --version
  qemu-system-mips -machine help
  "$PY" --version
  "$PY" emu_boot_probe.py --help
  for t in binwalk xz 7z unsquashfs cpio file readelf qemu-system-mips curl ss go; do command -v "$t"; done
  k="$HOME/datasets/kernels/mipseb"
  file "$k"/vmlinux-4.19.0-21-4kc-malta "$k"/modules/{mii,pcnet32}.ko
  sha256sum emu_boot_probe.py "$k"/vmlinux-4.19.0-21-4kc-malta "$k"/modules/{mii,pcnet32}.ko
  echo "Firmware components"
  sha256sum "$W"/{kernel.bin,initrd.raw,rootfs/sqfs.img,rootfs/modsqfs.img,rootfs/bin/busybox,rootfs/sqfs/bin/boa}
  strings "$W/rootfs/sqfs/bin/handler" | grep '^boa ' || :
  strings "$W/rootfs/modsqfs/lib/modules/3.18.24/extra/defdb.ko" | grep -E '^(vermagic|description)=' || :
  grep 'dev/defdb' "$OUT/initramfs-list.txt" || :
  strings "$W/rootfs/bin/mountfs" | grep -E '^(mount |/dev/mtdblock)' || :
  echo 'Firmware /etc/inittab and /etc/rc'
  cat "$W/rootfs/etc/inittab"
  cat -n "$W/rootfs/etc/rc"
} > "$OUT/environment.txt"

#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
{
  date -Is
  hostname
  uname -smr
  qemu-system-arm --version
  "$PY" -c 'import importlib.metadata as md; print("ubi-reader",md.version("ubi-reader"))'
  sha256sum emu_boot_probe.py "$KDIR"/vmlinuz-6.1.0-50-armmp "$KDIR"/modules/{virtio_net,virtio_mmio,failover,net_failover}.ko
  echo '=== DTB header strings at 3836800 ==='
  dd if=sample.fw bs=1M iflag=skip_bytes,count_bytes skip=3836800 count=6181 status=none | strings | head -45
  echo '=== QEMU board models ==='
  qemu-system-arm -machine help
  echo '=== Module builds for sample ==='
  for f in "$ROOT"/kmodule/{bspdriver,netdriver,GN25L95,zte_gpon}.ko; do
      echo "${f##*/}"
      readelf -p .modinfo "$f" | grep 'vermagic' || :
  done
  echo '=== Linux virtual machine configuration ==='
  grep -E '^CONFIG_(VIRTIO(_MMIO|_NET)?|DEVTMPFS|MTD|MTD_RAM|MTD_MTDRAM|OVERLAY_FS|AEABI|BINFMT_ELF|BLK_DEV_INITRD|FAILOVER|NET_FAILOVER|BRIDGE|JFFS2_FS|SERIAL_AMBA_PL011_CONSOLE|RD_GZIP)=' "$KDIR"/config-6.1.0-50-armmp
  echo '=== Startup paths ==='
  cat "$ROOT"/init; echo
  cat "$ROOT"/etc/inittab
  grep -anE '^(\. /etc/default/|for i in /etc/rcS.d/|PON_MODE_FILE=|pc&|hostname )' "$ROOT"/etc/init.d/rcS
  grep -anE 'sismac|insmod /kmodule/GN25L95|^PON_MODE_FILE' "$ROOT"/etc/rcS.d/S99modules
} > "$OUT/platform.txt" 2>&1

#!/usr/bin/env bash
set -eu
"$PY" out/unpack.py > "$OUT/parts.txt"
{
  cat "$OUT/parts.txt"
  file sample.fw
  cd "$W"
  file pkg/* parts/* original.cpio rootfs/{init,bin/busybox,sbin/httpd,usr/sbin/httpd} res/{usbkey,mplayer}
  for obj in parts/part{3,4}.elf rootfs/bin/{busybox,wpa_supplicant,wpa_cli} res/{usbkey,mplayer}; do
    echo "---- $obj ----"
    readelf -h "$obj"
    readelf -A "$obj" || true
    readelf -l "$obj" | grep interpreter || true
    readelf -d "$obj" | grep NEEDED || true
  done
  for s in etc/inittab etc/fstab etc/init.d/rcS etc/init.d/exT etc/wpa_init.sh; do
    echo "---- /$s ----"; cat "rootfs/$s"; echo
  done
  echo '---- firmware kernel / board strings ----'
  strings -a parts/linux.uImage | grep -E 'Linux version 2\.6|AT91SAM9G45|Atmel AT91SAM|^mem=[0-9]+M console=' || true
  echo '---- original CPIO listing ----'
  cpio --quiet -itv < original.cpio
  echo '---- unpacked files (mode, bytes, path, link) ----'
  find pkg parts rootfs res -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} > "$OUT/layout.txt" 2>&1

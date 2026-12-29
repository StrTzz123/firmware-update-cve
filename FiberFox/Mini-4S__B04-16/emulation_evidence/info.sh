#!/usr/bin/env bash
set -eu
{
  date -Is
  uname -srmo
  qemu-system-arm --version
  "$PY" -V
  for t in qemu-system-arm binwalk cpio readelf file curl ss; do command -v "$t"; done
  sha256sum sample.fw emu_boot_probe.py "$KDIR"/vmlinuz-* "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko
  grep -E 'CONFIG_(KUSER_HELPERS|AEABI|FB_SIMPLE|VIRTIO_NET|VIRTIO_MMIO|VFAT_FS|SERIAL_AMBA_PL011_CONSOLE|ARM_PSCI)=' "$KDIR"/config-*
  cd "$W"
  file res/logo.bmp
  sha256sum parts/part5.bin res/usr/Default.par
  strings rootfs/usr/share/udhcpc/8192cu.ko | grep '^vermagic='
  for f in parts/{part3,part4}.elf res/usbkey; do
    echo "---- $f ----"
    strings -a "$f" | grep -E '^linuxcom\.c$|^appmain: illegal|^usbkey\.c$|^/mnt/(appmain|linuxcom)$|^/dev/[[:alnum:]_.-]+$' | LC_ALL=C sort -u
  done
  echo '--- Web file names in rootfs and res (html, htm, asp, js, cgi, www, httpd) ---'
  find rootfs res \( -iname '*.htm' -o -iname '*.html' -o -iname '*.asp' -o -iname '*.js' -o -iname '*.cgi' -o -iname 'www' -o -iname httpd \) -printf '%p -> %l\n'
} > "$OUT/environment.txt" 2>&1

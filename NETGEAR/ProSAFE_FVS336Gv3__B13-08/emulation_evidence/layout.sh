#!/bin/bash
set -eu
{
  file sample.fw _work/*.img _work/root.cramfs _work/vendor.cpio
  for f in _work/vmlinux _work/rootfs/{bin/busybox,lib32/ld-2.4.so,pfrm2.0/{bin/{platformd,sqlite3,lua,cgi},sslvpn/bin/{firebase,smm,httpd},cavium-ethernet.ko}}; do
    echo "=== $f ==="; file "$f"; readelf -h "$f"
    readelf -l "$f" | grep 'interpreter' || :
  done
  echo '=== embedded initramfs (including device nodes listed only) ==='
  cpio -itv <_work/vendor.cpio
  echo '=== combined filesystem in _work/rootfs (CramFS under /pfrm2.0) ==='
  (cd _work/rootfs && find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3)
} >"${REPORT:-$PWD/out}/layout.txt"

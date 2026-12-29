#!/usr/bin/env bash
set -eu
cd "$W/rootfs"
{
  cat "$O/sample.sha256" "$O/extract.txt"
  echo '=== Original CPIO (paths, modes, original owner, sizes, link targets) ==='
  cat "$W/list"
  echo '=== Vendor ELF headers (relative to rootfs) ==='
  for f in init sbin/init bin/busybox sbin/systemconf bin/config-manager bin/lighttpd html/cgi-bin/parentcgi bin/sysupgrade; do
    echo "=== $f ==="
    file "$f"
    file -L "$f"
    readelf -h "$f"
    readelf -l "$f" | grep 'interpreter' || true
  done
  echo '=== Lab kernel and NIC modules ==='
  file "$HOME"/datasets/kernels/{vmlinux-4.19.0-21-4kc-malta,malta_419_modules/{mii,pcnet32}.ko}
  sha256sum "$HOME"/datasets/kernels/{vmlinux-4.19.0-21-4kc-malta,malta_419_modules/{mii,pcnet32}.ko}
  qemu-system-mipsel --version
} > "$O/layout.txt" 2>&1

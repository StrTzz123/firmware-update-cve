#!/usr/bin/env bash
set -eu
{
  file sample.fw
  cat "$OUT/sample.sha256" "$OUT/binwalk.txt" "$OUT/ubi.txt"
  printf '\nFIT description / kernel / board\n'
  head -c 220 sample.fw | strings
  dd if=sample.fw bs=1 skip=3803696 count=512 status=none | strings | head -6
  printf '\nRoot filesystem %s\n' "$ROOT"
  cd "$ROOT"
  printf 'product = %s\nversion = %s\n' "$(cat etc/product)" "$(cat etc/version)"
  for f in bin/busybox sbin/init sbin/syscfg sbin/syseventd usr/sbin/lighttpd usr/sbin/jnap usr/bin/lua; do
    printf '\n--- /%s ---\n' "$f"; file "$f"; file -L "$f"; readelf -h "$f"; readelf -A "$f"
  done
  printf '\nInventory (type, permissions, bytes, path, symlink target)\n'
  find . -printf '%y\t%m\t%s\t%p\t%l\n' | LC_ALL=C sort -k4
} > "$OUT/layout.txt"

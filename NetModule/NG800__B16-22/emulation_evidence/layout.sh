#!/bin/bash
set -euo pipefail
(
  cat "$O/sample.sha256" "$O/binwalk.txt" "$O/tlv.txt"
  file _work/payload-*
  cd "$W/rootfs"
  cat etc/release-info etc/inittab
  echo 'Guest absolute symlinks (host file may mark these as broken):'
  file boot/* sbin/init bin/busybox bin/sh lib/ld-musl-armhf.so.1
  for f in bin/busybox.nosuid usr/sbin/lighttpd usr/bin/php-cgi usr/bin/configd usr/bin/swupdate; do
    echo "===== /$f ====="
    file "$f"
    readelf -h "$f"
    readelf -l "$f" | grep -i interpreter
  done
  echo '===== tar -tvf _work/payload-1000 (archive paths and original modes) ====='
  cat "$O/archive.list"
) >"$O/layout.txt"

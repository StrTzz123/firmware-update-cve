#!/usr/bin/env bash
set -euo pipefail
cd "$RUN"
mkdir "$W/rootfs"
( cd "$W/rootfs"; cpio -idm --no-preserve-owner --no-absolute-filenames <"$W/initramfs.cpio" ) >>"$O/unpack.log" 2>&1
xz --format=lzma -dc "$W/rootfs/nos.lzma" >"$W/nos"
{
  cat "$O/archive.txt" "$O/package.txt" "$O/kernel-info.txt"
  file sample.fw _work/Image _work/initramfs.cpio _work/rootfs/{init,nos.lzma,webs.tar}
  for f in _work/nos _work/rootfs/{nos_console,usr/bin/busybox,usr/lib/systemd/systemd}; do
    echo; file "$f"; readelf -h "$f"; readelf -l "$f" | grep -F 'Requesting program interpreter' || :
  done
  echo '=== initramfs / newc (original file modes, links and owners) ==='
  cat "$W/cpio.lst"
  echo '=== webs.tar ==='
  tar -tvf "$W/rootfs/webs.tar"
} >"$O/layout.txt" 2>&1

#!/usr/bin/env bash
set -eu
{ cat out/sample.sha256; file sample.fw; 7z l sample.fw
  for archive in _work/outer/*/*/*.zip; do 7z l "$archive"; done
  cat out/components.txt
  for n in latest transition; do (
    cd _work/$n
    echo "=== $n ==="
    cat md5.txt
    md5sum Program.bin
    sha256sum Program.bin
    file uImage program/rootfs.fs program/sbin/init
    cat program/sbin/init rootfs/.version rootfs/etc/inittab
    ls -ld rootfs/init rootfs/sbin/init rootfs/usr/sbin/httpd
    for bin in program/bin/busybox update rootfs/{bin/busybox,usr/bin/{boardagent,devmng,update},program/bin/{core,daemon,mmi_client,mongoose},program/www/cgi-bin/main-cgi}; do
      test -f "$bin" || continue
      file "$bin"
      readelf -h "$bin"
      readelf -l "$bin" | grep interpreter || true
      readelf -d "$bin" | grep NEEDED || true
    done
    echo '=== SquashFS original metadata ==='
    unsquashfs -s program/rootfs.fs
    unsquashfs -lln program/rootfs.fs
    echo '=== extracted tree ==='
    find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  ); done
} >out/layout.txt 2>&1

#!/bin/bash
set -e
source "$HOME/lab_runs/B08-19/out/environment.sh"
python out/parts.py >out/parts.txt
jefferson -d _work/jffs2 _work/parts/oem.jffs2 >out/jffs2.log 2>&1
{
  file sample.fw
  stat --format='size=%s bytes' sample.fw
  cat out/sample.sha256 out/binwalk.txt out/parts.txt out/unpack.log
  echo '=== Model and ROM metadata ==='
  grep -H -E '^(Model=|RomVersion|oem =|web_resource =)' _work/{rootfs/etc,jffs2/config}/Static/System/General.conf _work/rootfs/app/version.conf
  (cd _work/rootfs
   echo '=== Firmware userspace ==='
   ls -l sbin/init bin/sh
   for name in bin/busybox app/bin/{phone,cfgd_server,lighttpd,fcgiserver.fcgi,netconfig,pmonitor} basic/bin/upgrader; do
      file "$name"
      readelf -h "$name"
      readelf -d "$name" | grep NEEDED || true
   done
   echo '=== SquashFS tree, links are not followed ==='
   LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  )
  echo '=== JFFS2 (as recovered) ==='
  if [ -d _work/jffs2 ]; then (cd _work/jffs2; LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3); fi
} >out/layout.txt 2>&1

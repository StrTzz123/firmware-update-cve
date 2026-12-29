#!/usr/bin/env bash
set -eu
cd "$BASE"
{
  echo '== Archive and payload =='
  sha256sum sample.fw
  file sample.fw
  7z l sample.fw
  b=$(echo _work/zip/SZX*/SZX*.bix)
  file "$b"; sha256sum "$b"
  cat "$OUT/binwalk.txt"
  echo 'LZMA @0x40 -> kernel.bin, gzip @0x4872d8 -> initrd.raw (newc)'
  strings _work/kernel.bin | grep -E '^Linux version |^RTL83[0-9x]{2} (ICTL|GPIO)' || :
  file _work/initrd.raw
  cd "$W/rootfs"
  file sqfs.img modsqfs.img
  cat etc/version etc/inittab
  echo '== Web configuration (directives only) =='
  grep -Ev '^#|^$' etc/boa.conf
  echo '== Programs and ELF headers =='
  ls -l init sbin bin/init bin/boa bin/initd home/web
  for f in bin/busybox bin/mountfs sqfs/bin/{initd,boa,inetd,polld,timed,cli} sqfs/home/web/cgi-bin/httpupload.cgi; do
    file "$f"; readelf -h "$f"; readelf -d "$f" | grep NEEDED || :
  done
  echo '== Original initramfs (including special nodes) =='
  cat "$OUT/initramfs-list.txt"
  echo '== Expanded rootfs (no host device nodes, /sqfs and /modsqfs expanded) =='
  LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} > "$OUT/layout.txt"

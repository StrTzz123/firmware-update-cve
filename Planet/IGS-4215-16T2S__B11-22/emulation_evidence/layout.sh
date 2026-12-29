#!/bin/bash
set -eu
{
  cat "$O/sample.sha256"
  file sample.fw
  unzip -l sample.fw
  file _work/zip/*bix _work/vmlinux_org.bin _work/initrd
  head -5 "$O/binwalk.txt"
  grep -E 'Linux kernel version|0x285000' "$O/binwalk_kernel.txt"
  strings _work/vmlinux_org.bin | grep 'Linux version 2.6.19'
  cd _work/rootfs
  cat etc/version
  cat etc/inittab
  grep -vE '^#|^$' etc/boa.conf
  echo '== Initial CPIO (including guest-only device nodes) =='
  cat "$O/initramfs.list"
  echo '== Expanded qshs trees (mode, bytes, path, link) =='
  find sqfs modsqfs -printf '%M %s %p %l\n' | sort
  echo '== ELF headers and shared-library dependencies =='
  for f in bin/busybox bin/mountfs sqfs/bin/{initd,inetd,polld,swctrl,boa} sqfs/home/web/cgi-bin/*; do
    test -f "$f" || continue
    file "$f"
    if file -b "$f" | grep -q '^ELF'; then readelf -h "$f"; readelf -d "$f" | grep NEEDED || :; fi
  done
  file "$HOME"/datasets/kernels/mipseb/vmlinux* "$HOME"/datasets/kernels/mipseb/modules/*.ko
  echo '== Startup script =='
  cat etc/rc
} >"$O/layout.txt"

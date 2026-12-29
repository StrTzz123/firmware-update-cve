#!/usr/bin/env bash
set -euo pipefail
cd "$W"
gzip -dc tools/boot/vmlinuz-6.8.0-31-generic > Image
file Image
(cd rootfs && find . -print0 | LC_ALL=C sort -z | cpio --null --create -H newc --owner=0:0) | gzip -1 > raw.cpio.gz
date -Is
rc=0
args=(qemu-system-aarch64 -M virt -cpu cortex-a72 -accel tcg -smp 2 -m 1024M -nodefaults -display none -monitor none -no-reboot -nic none -kernel "$W/Image" -initrd "$W/raw.cpio.gz" -append 'console=ttyAMA0,115200 rdinit=/sbin/init loglevel=7 panic=-1' -serial "file:$O/console.raw.log" -pidfile "$W/raw.pid")
printf '%q ' "${args[@]}"; echo
timeout -k 5 70 "${args[@]}" || rc=$?
echo "QEMU exit=$rc"
date -Is

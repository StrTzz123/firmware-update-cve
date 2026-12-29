#!/bin/bash
set -euo pipefail
mkdir -p out/vendor
tail -c +65 _work/rootfs/usr/kernel.img >_work/vendor.zImage
(
cd _work/rootfs
find . -print0 | LC_ALL=C sort -z | cpio -o --null -H newc --owner=0:0 >../vendor.cpio
) 2>out/vendor/cpio.log
q=(qemu-system-arm -name B09-22-vendor -machine virt -cpu cortex-a7 -accel tcg -smp 1 -m 512M -display none -nodefaults -no-reboot -monitor none -nic none -serial file:out/vendor/console.log -kernel _work/vendor.zImage -initrd _work/vendor.cpio -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 panic=-1' -pidfile _work/vendor.pid)
printf '%q ' "${q[@]}" >out/vendor/argv.txt
date -u >out/vendor/status
rc=0
timeout --kill-after=4s 18s "${q[@]}" >out/vendor/qemu.log 2>&1 || rc=$?
echo "timeout_exit=$rc" >>out/vendor/status
wc -c out/vendor/console.log >>out/vendor/status
date -u >>out/vendor/status

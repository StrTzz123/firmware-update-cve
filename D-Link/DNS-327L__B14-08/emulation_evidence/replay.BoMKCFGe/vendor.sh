#!/usr/bin/env bash
set -eu
if pgrep -a qemu-system | grep -F "$LAB/_work/"; then exit 16; fi
qemu-system-arm -machine help > out/machines.txt
{
  qemu-system-arm --version
  file _work/zImage _work/ramdisk
  sha256sum _work/zImage _work/ramdisk "$HOME"/datasets/kernels/arm_virt/{vmlinuz-6.1.0-50-armmp,modules/{virtio_mmio,failover,net_failover,virtio_net}.ko}
} > out/platform.txt
rc=0
timeout -k 4s 15s qemu-system-arm -M virt,highmem=off -accel tcg -cpu cortex-a15 -m 512M -smp 1 -display none -monitor none -no-reboot -serial stdio -nic none -kernel "$LAB/_work/zImage" -initrd "$LAB/_work/ramdisk" -append 'console=ttyAMA0,115200 root=/dev/ram0 rw earlyprintk panic=-1' </dev/null > out/vendor.console.log 2>&1 || rc=$?
echo "$rc" > out/vendor.exit

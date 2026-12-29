#!/usr/bin/env bash
set -eu
python "$O/vendor.py"
python "$O/pack.py" "$W/rootfs" > "$W/vendor.cpio"
mkdir -p "$O/vendor"
cmd=(qemu-system-aarch64 -name B10-30-vendor -machine virt,gic-version=2 -cpu cortex-a53 -accel tcg -m 768M -smp 2 -display none -no-user-config -nodefaults -no-reboot -monitor none -nic none -kernel "$W/vendor.Image" -initrd "$W/vendor.cpio" -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=8 panic=-1' -serial file:"$O/vendor/console.log")
printf '%q ' timeout -k 5s 20s "${cmd[@]}" > "$O/vendor/command.txt"
echo >> "$O/vendor/command.txt"
rc=0; timeout -k 5s 20s "${cmd[@]}" > "$O/vendor/qemu.log" 2>&1 || rc=$?
echo "$rc" > "$O/vendor/exit.txt"
wc -c "$O/vendor/"{console,qemu}.log

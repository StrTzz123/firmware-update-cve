#!/bin/bash
set -eu
if [[ -z ${B:-} || -z ${O:-} ]]; then . "$HOME/lab_runs/B16-22/out/env.sh"; fi
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
exec > "$O/stock-run.txt" 2>&1
date -Is
set -x
rc=0
timeout --kill-after=4s 20s /usr/bin/qemu-system-arm \
 -M virt,highmem=off -cpu cortex-a15 -m 512 -accel tcg -nodefaults -no-reboot -display none -monitor none -nic none \
 -serial file:"$O/stock-console.log" -kernel "$W/rootfs/boot/kernel.bin" -initrd "$W/boot.cpio.gz" \
 -append 'earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 rdinit=/init loglevel=8 panic=1' \
 -pidfile "$W/stock.pid" >"$O/stock-qemu.log" 2>&1 || rc=$?
set +x
echo "timeout_exit=$rc"
wc -c "$O/stock-console.log"
date -Is

#!/usr/bin/env bash
# Loader compatibility check. No guest networking. The original uImage is read as-is.
set -eu
mkdir "$O/stock"
log=$O/stock
cmd=(/usr/bin/qemu-system-mips -name B10-26-stock -M malta -cpu 24Kf -accel tcg -m 256 -smp 1 -display none -monitor none -no-user-config -no-reboot -nic none -kernel "$W"/rpm/vmlinux-* -initrd "$W/image.cpio" -append "console=ttyS0,115200 rdinit=/lab/boot panic=-1 loglevel=7 labmode=init" -serial "file:$log/console.log")
date -Is >"$log/loader.log"
printf '%q ' timeout -k 3s 12s "${cmd[@]}" >>"$log/loader.log"
printf '\n' >>"$log/loader.log"
rc=0
timeout -k 3s 12s "${cmd[@]}" </dev/null >"$log/stdout.log" 2>"$log/qemu.stderr.log" || rc=$?
echo "exit=$rc" >>"$log/loader.log"
date -Is >>"$log/loader.log"

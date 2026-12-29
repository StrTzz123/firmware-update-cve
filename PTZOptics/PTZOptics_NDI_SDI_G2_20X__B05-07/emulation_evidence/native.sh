#!/usr/bin/env bash
set -eu
cd "$LAB"
if pgrep -a qemu-system | grep -F "$LAB/"; then exit 2; fi
rc=0
{ set -x
timeout -k 3s 12s qemu-system-arm -name B05-07-native -M virt,highmem=off -cpu cortex-a7 -accel tcg -m 512 -nodefaults -no-user-config -display none -monitor none -nic none -serial "file:$OUT/native.console.log" -no-reboot -kernel "$WORK/firmware.zImage" -append "console=ttyAMA0,115200 earlyprintk loglevel=8 panic=-1" >"$OUT/native.stderr" 2>&1 || rc=$?
set +x; } 2>"$OUT/native.command"
printf 'exit=%s\n' "$rc" >"$OUT/native.exit"
wc -c "$OUT"/native.{console.log,stderr} >>"$OUT/native.exit"

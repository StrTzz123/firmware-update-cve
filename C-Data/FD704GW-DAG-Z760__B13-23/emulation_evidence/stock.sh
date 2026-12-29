#!/bin/bash
set -euo pipefail
source "$HOME/lab_runs/B13-23/out/env.sh"
if pgrep -a qemu-system | grep -F "$W/"; then exit 1; fi
mkdir -p "$OUT/stock"
"$PY" "$OUT/prepare.py" native
"$PY" "$OUT/mkinitrd.py" native >"$OUT/stock/pack.log"
sha256sum "$W/zImage" "$W/board.dtb" "$W/root.cpio.gz" >>"$OUT/stock/pack.log"
file "$W/zImage" "$W/board.dtb" >>"$OUT/stock/pack.log"
cmd=(/usr/bin/qemu-system-arm -M virt,highmem=off -accel tcg -cpu cortex-a15 -m 512M -smp 2 -display none -monitor none -serial stdio -no-reboot -nic none -kernel "$W/zImage" -initrd "$W/root.cpio.gz" -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit=/init panic=-1 loglevel=8')
{
  date -Is
  printf '%q ' timeout -k 5s 20s "${cmd[@]}"
  echo
  rc=0
  timeout -k 5s 20s "${cmd[@]}" </dev/null >"$OUT/stock/console.log" 2>"$OUT/stock/qemu.stderr" || rc=$?
  echo "rc=$rc"
  date -Is
  wc -c "$OUT/stock/console.log"
} > "$OUT/stock/qemu.txt"

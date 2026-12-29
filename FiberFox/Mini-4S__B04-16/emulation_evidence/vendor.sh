#!/usr/bin/env bash
set -eu
D="$OUT/${1:-vendor}"
mkdir -p "$D"
qemu-system-arm -machine help > "$D/machines.txt"
# 512 MiB on vexpress-a9 includes the uImage load/entry address 0x70008000.
# This is a smoke test, not an AT91 model. No disk, host devices or network.
args=(qemu-system-arm -M vexpress-a9,audiodev=quiet -cpu "${2:-cortex-a9}" -m 512 -accel tcg -nodefaults -display none
      -audiodev none,id=quiet -nic none -no-reboot -serial "file:$D/console.log" -monitor stdio
      -kernel "$W/parts/linux.uImage" -append "console=ttyS0,115200 init=/init")
printf '%q ' "${args[@]}" > "$D/argv.txt"; echo >> "$D/argv.txt"
date -Is > "$D/times.txt"
set +e
{ sleep 2; echo 'info status'; echo 'info registers'; sleep 4; echo 'info registers'; echo quit; } |
  timeout -k 2s 12s "${args[@]}" > "$D/monitor.log" 2> "$D/stderr.log"
echo "$?" > "$D/exit"
date -Is >> "$D/times.txt"
wc -c "$D/console.log" >> "$D/times.txt"

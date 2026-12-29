#!/bin/bash
set -euo pipefail
umask 077
source "$HOME/lab_runs/B07-08/out/recheck/env.sh"
mode=$1
case "$mode" in baseline|web|native|zimage) ;; *) exit 2;; esac
exec 9>"$S/vm.lock"
flock -n 9
if pgrep -a qemu-system | grep -F "$LAB/"; then echo "B07-08 is running" >&2; exit 1; fi
test -x "$R/linuxrc"
"$PY" "$S/mkinitrd.py" "$R" "$K/modules" "$W/boot.cpio.gz" "$S/guest"
kernel="$K/vmlinuz-6.1.0-50-armmp"
if [ "$mode" = native ]; then kernel="$R/boot/uImage"; fi
if [ "$mode" = zimage ]; then kernel="$W/firmware.zImage"; fi
isolate_lab "$PY" "$S/runvm.py" "$mode" "$kernel" "$W/boot.cpio.gz" "$O/$mode"

#!/bin/bash
set -eu
source "$HOME/lab_runs/B13-23/out/env.sh"
export IOT_QEMU_ARM="$OUT/qemu-system-arm"
cd "$HARNESS"
"$PY" "$LAB/emu_boot_probe.py" --help > "$OUT/probe-help.txt" 2>&1
rc=0
"$PY" "$LAB/emu_boot_probe.py" --rootfs "$ROOT" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
echo "$rc" > "$OUT/boot.exit"
cat "$OUT/boot.log"

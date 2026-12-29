#!/usr/bin/env bash
set -eu
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-07/emu_boot_probe.py --rootfs "$WORK/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
printf '%s\n' "$rc" > "$OUT/boot.exit"
# Early return prints JSON to stdout only. Keep the exact original if valid.
if [ ! -s "$OUT/boot.json" ] && python -m json.tool "$OUT/boot.log" >/dev/null 2>&1; then
    cp "$OUT/boot.log" "$OUT/boot.json"
fi

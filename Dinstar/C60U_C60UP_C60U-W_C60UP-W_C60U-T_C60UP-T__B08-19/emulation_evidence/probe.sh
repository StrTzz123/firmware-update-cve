#!/bin/bash
set -e
source "$HOME/lab_runs/B08-19/out/environment.sh"
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-19/emu_boot_probe.py --rootfs "$BASE/_work/rootfs" --probe "GET /" --json "$BASE/out/boot.json" > "$BASE/out/boot.log" 2>&1 || rc=$?
echo "$rc" >"$BASE/out/boot.exit"
# The probe exits before --json for early profile errors. Keep the stdout bytes as-is.
if [ ! -f "$BASE/out/boot.json" ] && python -m json.tool "$BASE/out/boot.log" >/dev/null 2>&1; then
  cp "$BASE/out/boot.log" "$BASE/out/boot.json"
fi

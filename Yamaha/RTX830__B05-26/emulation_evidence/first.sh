#!/usr/bin/env bash
set -eu
B="$HOME/lab_runs/B05-26"
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-26/emu_boot_probe.py --rootfs "$B/_work/rootfs" --probe "GET /" --json ~/lab_runs/B05-26/out/boot.json > ~/lab_runs/B05-26/out/boot.log 2>&1 || rc=$?
echo "$rc" > "$B/out/boot.exit"
if [[ ! -s "$B/out/boot.json" ]] && python -m json.tool "$B/out/boot.log" >/dev/null 2>&1; then
  cp "$B/out/boot.log" "$B/out/boot.json"
fi

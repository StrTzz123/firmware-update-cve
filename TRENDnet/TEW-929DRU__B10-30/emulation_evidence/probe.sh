#!/usr/bin/env bash
set -u
cd ~/IotAgentQemu || exit 1
~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-30/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -s "$O/boot.json" ]; then
  python -m json.tool "$O/boot.log" > "$O/boot.json" || rm -f "$O/boot.json"
fi

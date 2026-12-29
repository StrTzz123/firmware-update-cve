#!/bin/bash
set -eu
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-26/emu_boot_probe.py --rootfs "$w/rootfs" --probe "GET /" --json "$out/boot.json" > "$out/boot.log" 2>&1 || rc=$?
echo "$rc" > "$out/boot.exit"
# The early-return branches only print JSON, without writing --json.
if [ ! -e "$out/boot.json" ] && python -m json.tool "$out/boot.log" >/dev/null 2>&1; then
  cp "$out/boot.log" "$out/boot.json"
  printf 'Copied verbatim from stdout on early exit.\n' > "$out/boot.json.source"
fi

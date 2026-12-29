#!/bin/bash
set -eu
base=$PWD
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-17/emu_boot_probe.py --rootfs "$base/_work/rootfs" --probe "GET /" --json ~/lab_runs/B04-17/out/boot.json > ~/lab_runs/B04-17/out/boot.log 2>&1 || rc=$?
echo "$rc" >"$base/out/boot.exit"
if [ ! -e "$base/out/boot.json" ] && python -m json.tool "$base/out/boot.log" >/dev/null 2>&1; then
  cp "$base/out/boot.log" "$base/out/boot.json"
  echo 'boot.json copied from JSON stdout on early return' >"$base/out/boot.note"
fi

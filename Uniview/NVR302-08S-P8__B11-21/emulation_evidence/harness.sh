#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B11-21/out/env.sh"
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-21/emu_boot_probe.py --help > "$LAB/out/boot-help.txt"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-21/emu_boot_probe.py --rootfs "$LAB/_work/latest/rootfs" --probe "GET /" --json ~/lab_runs/B11-21/out/boot.json > ~/lab_runs/B11-21/out/boot.log 2>&1 || rc=$?
echo "$rc" >"$LAB/out/boot.exit"
if [ ! -s "$LAB/out/boot.json" ] && python -m json.tool "$LAB/out/boot.log" >/dev/null 2>&1; then
  cp "$LAB/out/boot.log" "$LAB/out/boot.json"
  echo 'JSON copied from stdout for early return' >>"$LAB/out/boot.exit"
fi

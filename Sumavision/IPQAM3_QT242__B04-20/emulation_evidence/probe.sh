#!/usr/bin/env bash
set -eu
source out/env.sh
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-20/emu_boot_probe.py --help >"$LAB/out/probe-help.txt" 2>&1
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-20/emu_boot_probe.py --rootfs "$TREE" --probe "GET /" --json ~/lab_runs/B04-20/out/boot.json > ~/lab_runs/B04-20/out/boot.log 2>&1 || rc=$?
echo "$rc" > "$LAB/out/boot.exit"
if [[ ! -e "$LAB/out/boot.json" ]]; then
   python -m json.tool "$LAB/out/boot.log" > "$LAB/_work/parsed.json" && cp "$LAB/_work/parsed.json" "$LAB/out/boot.json"
fi

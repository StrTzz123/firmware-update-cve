#!/usr/bin/env bash
set -eu
source out/qt242/env.sh
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-20/emu_boot_probe.py --help >"$LAB/out/qt242/probe-help.txt" 2>&1
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-20/emu_boot_probe.py --rootfs "$TREE" --probe "GET /" --json ~/lab_runs/B04-20/out/qt242/boot.json > ~/lab_runs/B04-20/out/qt242/boot.log 2>&1 || rc=$?
echo "$rc" > "$LAB/out/qt242/boot.exit"
if [[ ! -e "$LAB/out/qt242/boot.json" ]]; then
   python -m json.tool "$LAB/out/qt242/boot.log" > "$LAB/_work/qt242/parsed.json" && cp "$LAB/_work/qt242/parsed.json" "$LAB/out/qt242/boot.json"
fi

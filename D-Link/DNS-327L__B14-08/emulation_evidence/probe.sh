#!/usr/bin/env bash
set -eu
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-08/emu_boot_probe.py --rootfs "$LAB/_work/rootfs" --probe "GET /" --json "$LAB/out/boot.json" > "$LAB/out/boot.log" 2>&1 || rc=$?
echo "$rc" > "$LAB/out/boot.exit"
python "$LAB/out/boot_record.py"

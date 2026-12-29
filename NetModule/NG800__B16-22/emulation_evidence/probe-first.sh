#!/bin/bash
set -eu
if [[ -z ${B:-} || -z ${O:-} ]]; then . "$HOME/lab_runs/B16-22/out/env.sh"; fi
cd ~/IotAgentQemu
date -Is > "$O/harness-time.txt"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B16-22/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "exit_status=$rc" >> "$O/harness-time.txt"
date -Is >> "$O/harness-time.txt"

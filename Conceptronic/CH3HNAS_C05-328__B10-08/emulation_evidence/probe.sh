#!/bin/bash
set -u
source "$HOME/lab_runs/B10-08/out/env.sh"
export IOT_QEMU_ARM="$S/probe-qemu"
cd "$HOME/IotAgentQemu" || exit 1
"$HOME/.conda/envs/iotverify/bin/python" "$HOME/lab_runs/B10-08/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1
result=$?
echo "$result" >"$O/probe.exit"
exit "$result"

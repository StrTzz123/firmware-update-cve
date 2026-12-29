#!/bin/bash
set -eu
cd "$HOME/IotAgentQemu"
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --help >"$O/probe-help.txt" 2>&1
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.exit"

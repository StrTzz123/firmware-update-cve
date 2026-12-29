#!/usr/bin/env bash
set -eu
base="$PWD"
cd "$HOME/IotAgentQemu"
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$base/emu_boot_probe.py" --rootfs "$base/_work/rootfs" --probe "GET /" --json "$base/out/boot.json" >"$base/out/boot.log" 2>&1 || rc=$?
echo "$rc" >"$base/out/boot.exit"
if [ ! -f "$base/out/boot.json" ]; then
    # Early return prints a JSON object to stdout only. Preserve it byte for byte.
    python -m json.tool "$base/out/boot.log" >/dev/null && cp "$base/out/boot.log" "$base/out/boot.json"
fi

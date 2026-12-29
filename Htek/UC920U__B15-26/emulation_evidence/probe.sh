#!/usr/bin/env bash
set -eu
cd "$HOME/IotAgentQemu"
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$B/_work/rootfs" --probe "GET /" --json "$B/out/boot.json" > "$B/out/boot.log" 2>&1 || rc=$?
echo "$rc" >"$B/out/boot.exit"
# The stock tool prints JSON to stdout only for early returns.
if [ ! -s "$B/out/boot.json" ] && "$PY" -m json.tool "$B/out/boot.log" > /dev/null; then cp "$B/out/boot.log" "$B/out/boot.json"; fi

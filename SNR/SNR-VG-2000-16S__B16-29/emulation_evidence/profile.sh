#!/bin/bash
set -euo pipefail
cd "$HOME/IotAgentQemu"
file="$LAB/out/$2"
status=0
"$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" \
   --rootfs "$LAB/_work/$1" --probe "GET /" --json "$file.json" > "$file.log" 2>&1 || status=$?
echo "$status" > "$file.exit"
# The tool prints valid JSON only to stdout on preflight failure.
if [ "$status" = 1 ] && python -m json.tool "$file.log" >/dev/null; then
    cp "$file.log" "$file.json"
fi
cat "$file.log"
